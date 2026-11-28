"""Puppet engine: the real vLLM frontend with the GPU core replaced by a script.

Everything above EngineCore is the real vLLM code path: request validation,
chat-template rendering, tokenisation, InputProcessor, OutputProcessor
(incremental detokeniser, delta coalescing), reasoning/tool parsers, SSE, and
every API surface (chat completions, responses, anthropic messages).

Only `EngineCoreClient` is replaced.  The puppet core
  * records the exact prompt token ids of every request (the model boundary),
  * emits token ids chosen by a test script instead of by sampling.

Control plane (same HTTP port, under /puppet):
  POST /puppet/script   {"rules": [{"match": <regex on prompt text>|null, "actions": [action, ...]}, ...]}
  GET  /puppet/trace    -> every request seen: prompt text/ids, emitted text/ids
  POST /puppet/reset

An action is what "the model decides to do" on one turn:
  {"content": str|None, "reasoning": str|None,
   "tool_calls": [{"name": str, "arguments": {...}}],
   "raw": str|None,            # emit this exact text instead (malformed output)
   "chunks": [int, ...]|int,   # tokens per engine step (delta coalescing)
   "truncate": int|None,       # stop after N tokens with finish_reason=length
   "error_after": int|None,    # engine error after N tokens (stream breaks / 500)
   "delay": float}             # seconds between engine steps
Run:  python puppet_vllm.py <normal `vllm serve` args>
"""
from __future__ import annotations

import asyncio
import contextvars
import copy
import json
import os
import re
import sys
import time
from types import SimpleNamespace

from fastapi import APIRouter, Request

os.environ.setdefault("VLLM_NO_USAGE_STATS", "1")
os.environ.setdefault("DO_NOT_TRACK", "1")
os.environ.setdefault("VLLM_TARGET_DEVICE", "cpu")  # no GPU needed: there is no model

from vllm.platforms.cpu import CpuPlatform  # noqa: E402

# The CPU platform insists on a kernel backend we never use.
CpuPlatform.check_and_update_config = classmethod(lambda cls, cfg: None)

from vllm.v1.engine import EngineCoreOutput, EngineCoreOutputs, FinishReason  # noqa: E402
from vllm.v1.engine import core_client as _cc  # noqa: E402


class PuppetState:
    def __init__(self):
        self.rules: list[dict] = []
        self.trace: list[dict] = []
        self.default_action = {"content": "DONE"}
        self.http: list[dict] = []      # HTTP-boundary observations, in arrival order
        self.core = None


STATE = PuppetState()
REF = contextvars.ContextVar("puppet_ref", default=False)   # reference-render request: do not consume the script
CUR = contextvars.ContextVar("puppet_http", default=None)   # the HTTP record this engine request belongs to


class Capture:
    """Pure ASGI middleware: record every POST /v1/* request and response body."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope.get("method") != "POST" or not scope["path"].startswith("/v1/"):
            return await self.app(scope, receive, send)
        ref = dict(scope["headers"]).get(b"x-puppet-ref") == b"1"
        rec = {"seq": len(STATE.http), "path": scope["path"], "ref": ref, "req": b"", "status": None, "resp": b""}
        STATE.http.append(rec)
        t1, t2 = REF.set(ref), CUR.set(rec)

        async def rcv():
            m = await receive()
            if m["type"] == "http.request":
                rec["req"] += m.get("body", b"")
            return m

        async def snd(m):
            if m["type"] == "http.response.start":
                rec["status"] = m["status"]
            elif m["type"] == "http.response.body":
                rec["resp"] += m.get("body", b"")
            await send(m)

        try:
            await self.app(scope, rcv, snd)
        finally:
            REF.reset(t1)
            CUR.reset(t2)


class Wire:
    """Derive the model's native wire format for an assistant turn from its own
    chat template: render(history + [assistant]) minus render(history + gen prompt)."""

    def __init__(self, tokenizer, chat_template=None):
        self.tok = tokenizer
        self.chat_template = chat_template
        self._eot = {}
        self.tools = [{"type": "function", "function": {"name": "f", "description": "d",
                                                         "parameters": {"type": "object", "properties": {}}}}]

    def _render(self, msgs, gen, kwargs=None):
        return self.tok.apply_chat_template(
            copy.deepcopy(msgs), tools=self.tools, tokenize=False,
            add_generation_prompt=gen, chat_template=self.chat_template, **(kwargs or {}))

    MARK = re.compile(r"<\|[^|<>\n]{1,40}\|>|<｜[^｜\n]{1,40}｜>|</?[A-Za-z_][\w:\-]{1,40}>|\[/?[A-Z_]{3,30}\]")

    def emit_text(self, action: dict) -> str:
        """Wire text of the turn WITHOUT the template's end-of-turn marker (a real engine stops there)."""
        if action.get("raw") is not None:
            return action["raw"]
        text = self._derive(action)
        key = json.dumps(action.get("kwargs") or {}, sort_keys=True)
        if key not in self._eot:
            try:
                suf = self._derive({"content": "ZZZQ", "kwargs": action.get("kwargs")}).split("ZZZQ")[-1]
            except Exception:  # noqa
                suf = ""
            m = self.MARK.search(suf)
            self._eot[key] = suf[m.start():].strip() if m else ""
        eot = self._eot[key]
        if eot and text.rstrip().endswith(eot):
            text = text.rstrip()[:-len(eot)]
        return text

    def _derive(self, action: dict) -> str:
        hist = [{"role": "user", "content": "x"}]
        msg = {"role": "assistant", "content": action.get("content") or ""}
        if action.get("reasoning"):
            msg["reasoning_content"] = action["reasoning"]
            msg["reasoning"] = action["reasoning"]
        if action.get("tool_calls"):
            msg["tool_calls"] = [
                {"id": OPT["id_style"].format(i=i + int(action.get("id_base", 0)), name=t["name"]), "type": "function",
                 "function": {"name": t["name"], "arguments": (json.dumps(t.get("arguments", {}), ensure_ascii=False)
                                                               if OPT["args_mode"] == "json" else t.get("arguments", {}))}}
                for i, t in enumerate(action["tool_calls"])]
            if not msg["content"]:
                # templates disagree on how "no text" must be spelled next to tool calls
                if OPT["content_mode"] == "none":
                    msg["content"] = None
                elif OPT["content_mode"] == "omit":
                    del msg["content"]
        kw = action.get("kwargs")
        base = self._render(hist, True, kw)
        full = self._render(hist + [msg], False, kw)
        if full.startswith(base):
            return full[len(base):]
        # the template may render earlier turns differently once an assistant turn follows:
        # anchor on a long tail of the generation prompt that still occurs in `full`
        for k in range(min(len(base), 120), 11, -1):
            idx = full.find(base[-k:])
            if idx >= 0:
                return full[idx + k:]
        return self._strip_header(base, self._lcp(base, full))

    def _strip_header(self, base, text):
        toks = self.MARK.findall(base)
        for k in (3, 2, 1):
            if len(toks) >= k:
                m = re.match(r"\s*" + r"\s*".join(re.escape(t) for t in toks[-k:]) + r"[ \t]*\n?", text)
                if m:
                    return text[m.end():].lstrip(" ")
        return text

    def _lcp(self, base, full):
        # else: longest common prefix, backed off so that no markup token is split
        # (the generation prompt may pre-open a block the history rendering does not have)
        n = 0
        while n < min(len(base), len(full)) and base[n] == full[n]:
            n += 1
        for m in re.finditer(r"<\|[^|<>\n]{1,40}\|?>|<[^<>\s]{1,40}\|>|</?[A-Za-z_][\w:\-]{1,40}>|\[/?[A-Z_]{3,30}\]", full):
            if m.start() < n < m.end():
                n = m.start()
                break
        return full[n:]


OPT = {"content_mode": "empty", "id_style": "call{i:05d}", "args_mode": "dict"}


def _so_dict(so):
    """The structured-output constraint attached to a request, as plain data (None if unconstrained)."""
    if so is None:
        return None
    out = {}
    for k in ("json", "regex", "choice", "grammar", "json_object", "structural_tag"):
        v = getattr(so, k, None)
        if v not in (None, False):
            out[k] = v if isinstance(v, (str, bool, int, float, list, dict)) else str(v)
    return out or None


class PuppetCore:
    """Stands in for AsyncMPClient."""

    engine_ranks_managed = [0]

    def __init__(self, vllm_config, renderer):
        self.vllm_config = vllm_config
        self.renderer = renderer
        self.tok = renderer.tokenizer
        self.wire = Wire(self.tok, chat_template=os.environ.get("PUPPET_CHAT_TEMPLATE_TEXT"))
        self.q: asyncio.Queue = asyncio.Queue()
        self.resources = SimpleNamespace(engine_dead=False)
        self.aborted: set[str] = set()
        self.tasks: set[asyncio.Task] = set()
        STATE.core = self

    # ---- data vs structure at the token level ------------------------------
    # A marker such as </think> or <tool_call> is usually one added token.  When the model *quotes* the marker
    # inside an argument or an answer it may emit that same token, or spell the text with ordinary tokens.
    # Text between the sentinels U+E000 .. U+E001 is data: every added token in it is re-spelled with ordinary
    # tokens, so that the decoded text is identical but no control token occurs.
    SENT = re.compile(r"(?:\ue000|\\ue000|\\uE000)(.*?)(?:\ue001|\\ue001|\\uE001)", re.S)

    def _added(self):
        if not hasattr(self, "_added_ids"):
            try:
                self._added_ids = set(self.tok.get_added_vocab().values())
            except Exception:  # noqa
                self._added_ids = None
        return self._added_ids

    def _spell(self, ids):
        """Re-spell added tokens with ordinary tokens; None if impossible."""
        added = self._added()
        if added is None:
            return None
        out = []
        for i in ids:
            if i not in added:
                out.append(i)
                continue
            s = self.tok.decode([i], skip_special_tokens=False)
            for k in range(1, len(s)):
                a = self.tok.encode(s[:k], add_special_tokens=False)
                b = self.tok.encode(s[k:], add_special_tokens=False)
                if a and b and not (set(a + b) & added) and self.tok.decode(a + b, skip_special_tokens=False) == s:
                    out += a + b
                    break
            else:
                return None
        return out

    def _encode(self, text):
        """-> (ids, text without sentinels, plain-info or None)"""
        if not self.SENT.search(text):
            return self.tok.encode(text, add_special_tokens=False), text, None
        ids, clean, pos, respelled, ok = [], "", 0, 0, True
        for m in self.SENT.finditer(text):
            seg = text[pos:m.start()]
            ids += self.tok.encode(seg, add_special_tokens=False) if seg else []
            raw = self.tok.encode(m.group(1), add_special_tokens=False)
            sp = self._spell(raw)
            if sp is None:
                ok, sp = False, raw
            respelled += int(sp != raw)
            ids += sp
            clean += seg + m.group(1)
            pos = m.end()
        seg = text[pos:]
        ids += self.tok.encode(seg, add_special_tokens=False) if seg else []
        clean += seg
        same = self.tok.decode(ids, skip_special_tokens=False) == self.tok.decode(
            self.tok.encode(clean, add_special_tokens=False), skip_special_tokens=False)
        return ids, clean, {"ok": bool(ok and same), "respelled": respelled}

    # ---- the only interesting part -------------------------------------
    def _pick(self, prompt_text: str) -> dict:
        if REF.get():
            return {"content": "REF"}
        for rule in STATE.rules:
            if rule.get("match") is None or re.search(rule["match"], prompt_text, re.S):
                if rule["actions"]:
                    return rule["actions"].pop(0)
        return dict(STATE.default_action)

    async def add_request_async(self, request) -> None:
        ids = [int(x) for x in request.prompt_token_ids]
        prompt_text = self.tok.decode(ids, skip_special_tokens=False)
        action = self._pick(prompt_text)
        so = _so_dict(getattr(request.sampling_params, "structured_outputs", None))
        text = self.wire.emit_text(action)
        out_ids, text, plain = self._encode(text)
        eos = self.tok.eos_token_id
        if eos is not None:
            # a real engine stops at the first EOS it samples
            out_ids = out_ids[:out_ids.index(eos)] if eos in out_ids else out_ids
            if not action.get("no_eos"):
                out_ids.append(eos)
        finish = FinishReason.STOP
        max_tokens = getattr(request.sampling_params, "max_tokens", None)
        limit = action.get("truncate")
        if action.get("truncate_frac") is not None:
            limit = max(1, min(len(out_ids) - 1, int(round(action["truncate_frac"] * len(out_ids)))))
        if max_tokens is not None and (limit is None or max_tokens < limit):
            limit = max_tokens if max_tokens < len(out_ids) else limit
        if limit is not None and limit < len(out_ids):
            out_ids = out_ids[:limit]
            finish = FinishReason.LENGTH
        cur = CUR.get()
        rec = {"request_id": request.request_id, "t": time.time(), "prompt_ids": ids,
               "ref": REF.get(), "http": cur["seq"] if cur else None, "n_emit": len(out_ids),
               "prompt_text": prompt_text, "action": action, "emit_text": text, "constraint": so, "plain": plain,
               "emit_ids": out_ids, "finish": str(finish),
               "emitted_text": self.tok.decode(out_ids, skip_special_tokens=False)}
        STATE.trace.append(rec)
        t = asyncio.create_task(self._run(request.request_id, out_ids, finish, action))
        self.tasks.add(t)
        t.add_done_callback(self.tasks.discard)

    async def _run(self, rid, out_ids, finish, action):
        chunks = action.get("chunks", 1)
        delay = action.get("delay", 0.0)
        i, k = 0, 0
        while i < len(out_ids):
            n = chunks if isinstance(chunks, int) else (chunks[k] if k < len(chunks) else 1)
            n = max(1, n)
            piece = out_ids[i:i + n]
            i += n
            k += 1
            last = i >= len(out_ids)
            if rid in self.aborted:
                return
            err_after = action.get("error_after")
            if err_after is not None and i >= err_after:
                # request-level engine failure in the middle of generation
                await self.q.put(EngineCoreOutputs(outputs=[EngineCoreOutput(
                    request_id=rid, new_token_ids=[], finish_reason=FinishReason.ERROR)]))
                return
            await self.q.put(EngineCoreOutputs(outputs=[EngineCoreOutput(
                request_id=rid, new_token_ids=piece,
                finish_reason=finish if last else None)]))
            await asyncio.sleep(delay)

    async def get_output_async(self):
        return await self.q.get()

    async def abort_requests_async(self, request_ids) -> None:
        self.aborted.update(request_ids)

    async def get_supported_tasks_async(self):
        return ("generate",)

    def shutdown(self, timeout=None):
        for t in list(self.tasks):
            t.cancel()

    def get_kv_event_sources(self):
        return {}

    def __getattr__(self, name):
        if name.endswith("_async"):
            async def _noop(*a, **k):
                return None
            return _noop
        raise AttributeError(name)


def _make_client(vllm_config, executor_class, log_stats, client_addresses=None,
                 client_count=1, client_index=0, renderer=None):
    return PuppetCore(vllm_config, renderer)


_cc.EngineCoreClient.make_async_mp_client = staticmethod(_make_client)


def _install_control_routes():
    from vllm.entrypoints.launchers import app as _app_mod
    from vllm.entrypoints.launchers.api_server import entry as _entry

    router = APIRouter(prefix="/puppet")

    @router.post("/script")
    async def script(req: Request):
        body = await req.json()
        STATE.rules = body.get("rules", [])
        if "default" in body:
            STATE.default_action = body["default"]
        return {"ok": True}

    @router.get("/trace")
    async def trace():
        return STATE.trace

    @router.get("/http")
    async def http():
        return [{**r, "req": r["req"].decode("utf-8", "replace"), "resp": r["resp"].decode("utf-8", "replace")}
                for r in STATE.http]

    @router.post("/wire")
    async def wire(req: Request):
        """What would the model emit for this action (text + token count)?  Lets a client mutate it."""
        action = await req.json()
        try:
            text = STATE.core.wire.emit_text(action)
        except Exception as e:  # noqa  (the template refuses this assistant turn)
            return {"error": f"{type(e).__name__}: {str(e)[:200]}"}
        try:
            base = STATE.core.wire._render([{"role": "user", "content": "x"}], True, action.get("kwargs"))
        except Exception:  # noqa
            base = None
        return {"text": text, "n_tokens": len(STATE.core.tok.encode(text, add_special_tokens=False)), "base": base}

    @router.post("/config")
    async def config(req: Request):
        OPT.update({k: v for k, v in (await req.json()).items() if k in OPT})
        return OPT

    @router.get("/info")
    async def info():
        tok = STATE.core.tok
        added = sorted(getattr(tok, "get_added_vocab", lambda: {})().keys())
        tpl = STATE.core.wire.chat_template or getattr(tok, "chat_template", None)
        if isinstance(tpl, dict):
            tpl = tpl.get("default") or next(iter(tpl.values()))
        knobs = []
        try:
            import jinja2, jinja2.meta
            from jinja2.sandbox import ImmutableSandboxedEnvironment
            env = ImmutableSandboxedEnvironment(extensions=["jinja2.ext.loopcontrols"])
            und = jinja2.meta.find_undeclared_variables(env.parse(tpl or ""))
            std = {"messages", "tools", "add_generation_prompt", "bos_token", "eos_token", "pad_token", "unk_token",
                   "raise_exception", "strftime_now", "documents", "date_string", "tools_in_user_message", "custom_tools"}
            knobs = sorted(und - std)
        except Exception as e:  # noqa
            knobs = ["<error: %s>" % str(e)[:80]]
        return {"added_tokens": added, "eos": getattr(tok, "eos_token", None), "knobs": knobs,
                "template_len": len(tpl or "")}

    @router.post("/reset")
    async def reset():
        STATE.http = []
        STATE.rules, STATE.trace = [], []
        STATE.default_action = {"content": "DONE"}
        return {"ok": True}

    orig = _entry.build_app

    def build_app(*a, **k):
        app = orig(*a, **k)
        app.include_router(router)
        from starlette.middleware import Middleware
        app.user_middleware.insert(0, Middleware(Capture))
        app.middleware_stack = None   # rebuilt lazily on the next request
        return app

    _entry.build_app = build_app


if __name__ == "__main__":
    _install_control_routes()
    from vllm.entrypoints.launchers.api_server.entry import main
    main()
