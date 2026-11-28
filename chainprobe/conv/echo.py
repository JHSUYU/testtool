"""The faithful client: the smallest agent loop that sends back exactly what the server returned.

It is the reference point for attribution.  A violation that appears with the faithful client is the serving side's
own (its answer, sent back verbatim the documented way, does not reproduce the conversation); a violation that appears
only with a framework is the framework's.  One loop per API dialect:

  chat        messages.append(<the message object of the response, as received>); tool results as role=tool
  responses   input += response.output (items as received); tool results as function_call_output
  anthropic   messages.append({"role": "assistant", "content": <content blocks as received>}); tool_result blocks

The client is honest about failures: an HTTP error, an answer cut by the token limit or tool-call arguments that are
not JSON raise, and the failed user turn is rolled back.
"""
import inspect
import json

import httpx

from . import dialects as DL
from .common import ASK, MAXC, SYS_C, SYS_P, call, probes

TYPES = {str: "string", int: "integer", bool: "boolean", float: "number"}


def schema(f):
    props, req = {}, []
    for n, p in inspect.signature(f).parameters.items():
        props[n] = {"type": TYPES.get(p.annotation, "string")}
        if p.default is inspect.Parameter.empty:
            req.append(n)
    return {"type": "object", "properties": props, "required": req}


def tool_defs(dialect, fns):
    out = []
    for name, f in fns.items():
        d, s = (f.__doc__ or name).strip(), schema(f)
        if dialect == "chat":
            out.append({"type": "function", "function": {"name": name, "description": d, "parameters": s}})
        elif dialect == "responses":
            out.append({"type": "function", "name": name, "description": d, "parameters": s})
        else:
            out.append({"name": name, "description": d, "input_schema": s})
    return out


class Incomplete(RuntimeError):
    pass


def _sse_chat(txt):
    """Assemble a streamed chat answer into the message a client library would hand to the application."""
    msg, acc, finish = {"role": "assistant", "content": None}, {}, None
    for ch in DL._events(txt):
        for c in ch.get("choices") or []:
            finish = c.get("finish_reason") or finish
            dl = c.get("delta") or {}
            for k in ("content", "reasoning", "reasoning_content"):
                if dl.get(k):
                    msg[k] = (msg.get(k) or "") + dl[k]
            for tc in dl.get("tool_calls") or []:
                a = acc.setdefault(tc.get("index", 0), {"id": None, "type": "function", "function": {"name": "", "arguments": ""}})
                a["id"] = a["id"] or tc.get("id")
                f = tc.get("function") or {}
                a["function"]["name"] += f.get("name") or ""
                a["function"]["arguments"] += f.get("arguments") or ""
    if acc:
        msg["tool_calls"] = [a for _, a in sorted(acc.items())]
    return msg, finish


class Loop:
    def __init__(self, dialect, backend, system, fns, stream):
        self.d, self.base, self.model, self.system, self.fns, self.stream = dialect, backend[0], backend[1], system, fns, stream
        self.h = httpx.Client(timeout=40)
        self.state = []            # chat: messages after the system message; responses: input items; anthropic: messages
        self.tools = tool_defs(dialect, fns)

    def post(self):
        if self.d == "chat":
            path, body = "/v1/chat/completions", {"model": self.model, "messages": [{"role": "system", "content": self.system}] + self.state}
        elif self.d == "responses":
            path, body = "/v1/responses", {"model": self.model, "instructions": self.system, "input": self.state}
        else:
            path, body = "/v1/messages", {"model": self.model, "system": self.system, "messages": self.state, "max_tokens": 2048}
        body["tools"] = self.tools
        if self.stream:
            body["stream"] = True
        r = self.h.post(self.base + path, json=body)
        if r.status_code >= 400:
            raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
        if self.stream:
            err = DL.stream_error(r.text)
            if err:
                raise RuntimeError("error in stream: " + err)
        return r.text

    def run_tool(self, name, args):
        if isinstance(args, str):
            try:
                args = json.loads(args) if args.strip() else {}
            except Exception:  # noqa
                raise Incomplete("tool-call arguments are not JSON")
        if name not in self.fns:
            return f"error: unknown tool {name}"
        try:
            r = self.fns[name](**args)
            return r
        except Incomplete:
            raise
        except Exception as e:  # noqa
            return f"error: {type(e).__name__}: {e}"

    def step(self):
        """One model call.  Returns (final text or None, [(call id, name, arguments)])."""
        txt = self.post()
        if self.d == "chat":
            if self.stream:
                msg, finish = _sse_chat(txt)
            else:
                ch = json.loads(txt)["choices"][0]
                msg, finish = ch["message"], ch.get("finish_reason")
            if finish == "length":
                raise Incomplete("the answer was cut by the token limit")
            self.state.append(msg)
            calls = [(t.get("id"), t["function"]["name"], t["function"]["arguments"]) for t in msg.get("tool_calls") or []]
            for i, n, a in calls:
                self.state.append({"role": "tool", "tool_call_id": i, "content": self.run_tool(n, a)})
            return (None if calls else (msg.get("content") or "")), calls
        if self.d == "responses":
            obj = DL.responses_object(txt)
            if obj is None or obj.get("status") in ("incomplete", "failed"):
                raise Incomplete("the answer was cut by the token limit" if obj else "no final response")
            self.state.extend(obj.get("output") or [])
            calls = [(it.get("call_id"), it.get("name"), it.get("arguments")) for it in obj.get("output") or [] if it.get("type") == "function_call"]
            for i, n, a in calls:
                self.state.append({"type": "function_call_output", "call_id": i, "output": self.run_tool(n, a)})
            text = "".join(DL._text(it.get("content")) for it in obj.get("output") or [] if it.get("type") == "message")
            return (None if calls else text), calls
        m = DL.anthropic_message(txt)
        if m.get("stop_reason") == "max_tokens":
            raise Incomplete("the answer was cut by the token limit")
        blocks = m.get("content") or []
        if any(b.get("_invalid_json") is not None for b in blocks):
            raise Incomplete("tool-call arguments are not JSON")
        self.state.append({"role": "assistant", "content": blocks})
        calls = [(b.get("id"), b.get("name"), b.get("input")) for b in blocks if b.get("type") == "tool_use"]
        if calls:
            self.state.append({"role": "user", "content": [{"type": "tool_result", "tool_use_id": i, "content": self.run_tool(n, a)} for i, n, a in calls]})
        return (None if calls else "".join(b.get("text") or "" for b in blocks if b.get("type") == "text")), calls

    def user(self, q):
        keep = list(self.state)
        self.state.append({"role": "user", "content": q})
        try:
            for _ in range(MAXC):
                text, calls = self.step()
                if not calls:
                    return text
            raise RuntimeError("too many model calls")
        except BaseException:
            self.state = keep           # the failed user turn is rolled back
            raise


def make(dialect, topology, P, Cb, stream, compact=False):
    from .drivers import Driver
    cf = {f.__name__: f for f in probes("C")}
    pf = {f.__name__: f for f in probes("P")}
    if topology == "tool":
        def ask_helper(task: str) -> str:
            """Ask the helper agent to do a task."""
            try:
                out = Loop(dialect, Cb, SYS_C, cf, stream).user(task)
            except Exception as e:  # noqa
                raise RuntimeError(f"helper failed: {type(e).__name__}: {e}")
            if not (out or "").strip():
                raise RuntimeError("helper failed: it returned no answer")
            return out
        pf[ASK] = ask_helper
    lead = Loop(dialect, P, SYS_P, pf, stream)       # topology "fallback": P is a gateway model with a fallback behind it
    n = {"t": 0}

    def turn(q):
        n["t"] += 1
        if topology == "switch" and n["t"] == 2:
            lead.state = json.loads(json.dumps(lead.state))      # the stored conversation, reloaded, continues on the other backend
            lead.base, lead.model = Cb
        return lead.user(q)
    return Driver(turn, lambda task: call(ASK, task=task))
