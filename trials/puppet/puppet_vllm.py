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


STATE = PuppetState()


class Wire:
    """Derive the model's native wire format for an assistant turn from its own
    chat template: render(history + [assistant]) minus render(history + gen prompt)."""

    def __init__(self, tokenizer, chat_template=None):
        self.tok = tokenizer
        self.chat_template = chat_template
        self.tools = [{"type": "function", "function": {"name": "f", "description": "d",
                                                         "parameters": {"type": "object", "properties": {}}}}]

    def _render(self, msgs, gen):
        return self.tok.apply_chat_template(
            copy.deepcopy(msgs), tools=self.tools, tokenize=False,
            add_generation_prompt=gen, chat_template=self.chat_template)

    def emit_text(self, action: dict) -> str:
        if action.get("raw") is not None:
            return action["raw"]
        hist = [{"role": "user", "content": "x"}]
        msg = {"role": "assistant", "content": action.get("content") or ""}
        if action.get("reasoning"):
            msg["reasoning_content"] = action["reasoning"]
            msg["reasoning"] = action["reasoning"]
        if action.get("tool_calls"):
            msg["tool_calls"] = [
                {"id": f"call{i:05d}", "type": "function",
                 "function": {"name": t["name"], "arguments": t.get("arguments", {})}}
                for i, t in enumerate(action["tool_calls"])]
        base = self._render(hist, True)
        full = self._render(hist + [msg], False)
        if not full.startswith(base):
            # generation prompt may pre-open a block (e.g. "<think>\n"); fall back to
            # the longest common prefix so the emitted text still completes `full`.
            n = 0
            while n < min(len(base), len(full)) and base[n] == full[n]:
                n += 1
            return full[n:]
        return full[len(base):]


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

    # ---- the only interesting part -------------------------------------
    def _pick(self, prompt_text: str) -> dict:
        for rule in STATE.rules:
            if rule.get("match") is None or re.search(rule["match"], prompt_text, re.S):
                if rule["actions"]:
                    return rule["actions"].pop(0)
        return dict(STATE.default_action)

    async def add_request_async(self, request) -> None:
        ids = [int(x) for x in request.prompt_token_ids]
        prompt_text = self.tok.decode(ids, skip_special_tokens=False)
        action = self._pick(prompt_text)
        text = self.wire.emit_text(action)
        out_ids = self.tok.encode(text, add_special_tokens=False)
        eos = self.tok.eos_token_id
        if eos is not None and not action.get("no_eos"):
            # a real engine stops at the first EOS it samples
            out_ids = out_ids[:out_ids.index(eos)] if eos in out_ids else out_ids
            out_ids.append(eos)
        finish = FinishReason.STOP
        max_tokens = getattr(request.sampling_params, "max_tokens", None)
        limit = action.get("truncate")
        if max_tokens is not None and (limit is None or max_tokens < limit):
            limit = max_tokens if max_tokens < len(out_ids) else limit
        if limit is not None and limit < len(out_ids):
            out_ids = out_ids[:limit]
            finish = FinishReason.LENGTH
        rec = {"request_id": request.request_id, "t": time.time(), "prompt_ids": ids,
               "prompt_text": prompt_text, "action": action, "emit_text": text,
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

    @router.post("/reset")
    async def reset():
        STATE.rules, STATE.trace = [], []
        STATE.default_action = {"content": "DONE"}
        return {"ok": True}

    orig = _entry.build_app

    def build_app(*a, **k):
        app = orig(*a, **k)
        app.include_router(router)
        return app

    _entry.build_app = build_app


if __name__ == "__main__":
    _install_control_routes()
    from vllm.entrypoints.launchers.api_server.entry import main
    main()
