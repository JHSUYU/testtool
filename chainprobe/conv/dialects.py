"""API dialects: the same frontend is reached through Chat Completions, Responses and Anthropic Messages.

The checker works on one canonical view (chat-style messages and one response record), so that every invariant is
evaluated the same way whatever dialect the client spoke.  Only this file knows the wire formats.

  dialect_of(path)                 -> "chat" | "responses" | "anthropic" | None
  request(dialect, body)           -> {"messages": [...], "tools": [...]}        canonical view of a request
  response(dialect, http_record)   -> {"status", "content", "reasoning", "calls": [(id, name, arguments)], "finish"}
"""
import json

PATHS = {"/chat/completions": "chat", "/responses": "responses", "/messages": "anthropic"}


def dialect_of(path):
    for suffix, d in PATHS.items():
        if path.split("?")[0].rstrip("/").endswith(suffix):
            return d
    return None


def _text(x):
    if x is None:
        return ""
    if isinstance(x, str):
        return x
    if isinstance(x, list):
        return "".join(_text(p) for p in x)
    if isinstance(x, dict):
        if x.get("type") in ("text", "input_text", "output_text", "reasoning_text", "summary_text") or "text" in x:
            return _text(x.get("text"))
        if "content" in x:
            return _text(x["content"])
        return json.dumps(x, ensure_ascii=False)
    return str(x)


def _args(a):
    return a if isinstance(a, str) else json.dumps(a, ensure_ascii=False)


# ---------------------------------------------------------------- requests
def _req_anthropic(body):
    out = []
    if body.get("system"):
        out.append({"role": "system", "content": _text(body["system"])})
    for m in body.get("messages") or []:
        c = m.get("content")
        if isinstance(c, str):
            out.append({"role": m.get("role"), "content": c})
            continue
        text, reasoning, calls = [], [], []
        for b in c or []:
            t = b.get("type") if isinstance(b, dict) else None
            if t == "text":
                text.append(b.get("text") or "")
            elif t in ("thinking", "redacted_thinking"):
                reasoning.append(b.get("thinking") or "")
            elif t == "tool_use":
                calls.append({"id": b.get("id"), "type": "function", "function": {"name": b.get("name"), "arguments": _args(b.get("input"))}})
            elif t == "tool_result":
                out.append({"role": "tool", "tool_call_id": b.get("tool_use_id"), "content": _text(b.get("content"))})
        if m.get("role") == "assistant":
            msg = {"role": "assistant", "content": "".join(text)}
            if reasoning:
                msg["reasoning"] = "".join(reasoning)
            if calls:
                msg["tool_calls"] = calls
            out.append(msg)
        elif text:
            out.append({"role": m.get("role"), "content": "".join(text)})
    tools = [{"type": "function", "function": {"name": t.get("name"), "description": t.get("description") or "", "parameters": t.get("input_schema") or {}}}
             for t in body.get("tools") or [] if isinstance(t, dict) and t.get("name")]
    return {"messages": out, "tools": tools or None}


def _req_responses(body):
    out = []
    if body.get("instructions"):
        out.append({"role": "system", "content": _text(body["instructions"])})
    inp = body.get("input")
    if isinstance(inp, str):
        out.append({"role": "user", "content": inp})
        inp = []
    cur, pending, closed = None, "", True

    def assistant():
        nonlocal cur, pending, closed
        if cur is None or closed:
            cur = {"role": "assistant", "content": ""}
            if pending:
                cur["reasoning"], pending = pending, ""
            out.append(cur)
            closed = False
        return cur
    def flush():
        nonlocal pending
        if pending:                     # a turn that consisted of reasoning only
            out.append({"role": "assistant", "content": "", "reasoning": pending})
            pending = ""
    for it in inp or []:
        if not isinstance(it, dict):
            continue
        t = it.get("type") or ("message" if "role" in it else None)
        if t in ("function_call_output",) or (t == "message" and it.get("role") != "assistant"):
            flush()
        if t == "message":
            role = it.get("role")
            if role == "assistant":
                a = assistant()
                a["content"] += _text(it.get("content"))
            else:
                closed = True
                out.append({"role": "system" if role == "developer" else role, "content": _text(it.get("content"))})
        elif t == "function_call":
            assistant().setdefault("tool_calls", []).append(
                {"id": it.get("call_id"), "type": "function", "function": {"name": it.get("name"), "arguments": _args(it.get("arguments"))}})
        elif t == "function_call_output":
            closed = True
            out.append({"role": "tool", "tool_call_id": it.get("call_id"), "content": _text(it.get("output"))})
        elif t == "reasoning":
            closed = True
            pending += _text(it.get("content")) + _text(it.get("summary"))
    flush()
    tools = [{"type": "function", "function": {"name": t.get("name"), "description": t.get("description") or "", "parameters": t.get("parameters") or {}}}
             for t in body.get("tools") or [] if isinstance(t, dict) and t.get("type") == "function"]
    return {"messages": out, "tools": tools or None, "previous_response_id": body.get("previous_response_id")}


def request(dialect, body):
    if not isinstance(body, dict):
        return {"messages": None, "tools": None}
    if dialect == "anthropic":
        return _req_anthropic(body)
    if dialect == "responses":
        return _req_responses(body)
    return {"messages": body.get("messages"), "tools": body.get("tools")}


# ---------------------------------------------------------------- responses
class StreamError(RuntimeError):
    """The server reported an error inside a stream that had started with HTTP 200."""


def _events(txt, strict=False):
    for line in txt.splitlines():
        if line.startswith("data:"):
            s = line[5:].strip()
            if s and s != "[DONE]":
                try:
                    ev = json.loads(s)
                except Exception:  # noqa
                    continue
                if strict and isinstance(ev, dict) and (ev.get("error") or ev.get("type") in ("error", "response.failed")):
                    raise StreamError(json.dumps(ev.get("error") or ev)[:200])
                yield ev


def stream_error(txt):
    try:
        for _ in _events(txt, strict=True):
            pass
    except StreamError as e:
        return str(e)
    return None


def _resp_chat(txt, out):
    if txt.lstrip().startswith(("data:", "event:")):
        acc = {}
        for ch in _events(txt):
            for c in ch.get("choices") or []:
                out["finish"] = c.get("finish_reason") or out["finish"]
                dl = c.get("delta") or {}
                out["content"] += dl.get("content") or ""
                out["reasoning"] += dl.get("reasoning") or dl.get("reasoning_content") or ""
                for tc in dl.get("tool_calls") or []:
                    a = acc.setdefault(tc.get("index", 0), {"id": None, "name": "", "arguments": ""})
                    a["id"] = a["id"] or tc.get("id")
                    f = tc.get("function") or {}
                    a["name"] += f.get("name") or ""
                    a["arguments"] += f.get("arguments") or ""
        out["calls"] = [(a["id"], a["name"], a["arguments"]) for _, a in sorted(acc.items())]
        return
    ch = json.loads(txt)["choices"][0]
    m = ch["message"]
    out["finish"] = ch.get("finish_reason")
    out["content"] = m.get("content") or ""
    out["reasoning"] = m.get("reasoning") or m.get("reasoning_content") or ""
    out["calls"] = [(t.get("id"), t["function"]["name"], t["function"]["arguments"]) for t in m.get("tool_calls") or []]


def responses_object(txt):
    """The final Response object of a Responses API answer, streamed or not."""
    if txt.lstrip().startswith(("data:", "event:")):
        obj = None
        for ev in _events(txt):
            if ev.get("type") in ("response.completed", "response.incomplete", "response.failed") and isinstance(ev.get("response"), dict):
                obj = ev["response"]
        return obj
    return json.loads(txt)


def _resp_responses(txt, out):
    obj = responses_object(txt)
    if obj is None:
        out["error"] = "no final response event"
        return
    for it in obj.get("output") or []:
        t = it.get("type")
        if t == "message":
            out["content"] += _text(it.get("content"))
        elif t == "function_call":
            out["calls"].append((it.get("call_id"), it.get("name"), _args(it.get("arguments"))))
        elif t == "reasoning":
            out["reasoning"] += _text(it.get("content")) + _text(it.get("summary"))
    out["finish"] = "length" if obj.get("status") == "incomplete" else ("tool_calls" if out["calls"] else "stop")


def anthropic_message(txt):
    """The assistant message of an Anthropic Messages answer, streamed or not: {"content": [blocks], "stop_reason"}."""
    if not txt.lstrip().startswith(("data:", "event:")):
        return json.loads(txt)
    blocks, stop = {}, None
    for ev in _events(txt):
        t = ev.get("type")
        if t == "content_block_start":
            b = dict(ev.get("content_block") or {})
            if b.get("type") == "tool_use":
                b["_json"] = ""
            blocks[ev.get("index", 0)] = b
        elif t == "content_block_delta":
            b, d = blocks.setdefault(ev.get("index", 0), {"type": "text", "text": ""}), ev.get("delta") or {}
            if d.get("type") == "text_delta":
                b["text"] = (b.get("text") or "") + (d.get("text") or "")
            elif d.get("type") == "thinking_delta":
                b["thinking"] = (b.get("thinking") or "") + (d.get("thinking") or "")
            elif d.get("type") == "signature_delta":
                b["signature"] = (b.get("signature") or "") + (d.get("signature") or "")
            elif d.get("type") == "input_json_delta":
                b["_json"] = b.get("_json", "") + (d.get("partial_json") or "")
        elif t == "message_delta":
            stop = (ev.get("delta") or {}).get("stop_reason") or stop
    out = []
    for _, b in sorted(blocks.items()):
        if b.get("type") == "tool_use":
            raw = b.pop("_json", "")
            try:
                b["input"] = json.loads(raw) if raw.strip() else (b.get("input") or {})
            except Exception:  # noqa
                b["input"], b["_invalid_json"] = {}, raw
        out.append(b)
    return {"content": out, "stop_reason": stop}


def _resp_anthropic(txt, out):
    m = anthropic_message(txt)
    for b in m.get("content") or []:
        t = b.get("type")
        if t == "text":
            out["content"] += b.get("text") or ""
        elif t == "thinking":
            out["reasoning"] += b.get("thinking") or ""
        elif t == "tool_use":
            out["calls"].append((b.get("id"), b.get("name"), b.get("_invalid_json") if b.get("_invalid_json") is not None else _args(b.get("input"))))
    out["finish"] = {"max_tokens": "length", "tool_use": "tool_calls", "end_turn": "stop"}.get(m.get("stop_reason"), m.get("stop_reason"))


def response(dialect, h):
    out = {"status": h["status"], "content": "", "reasoning": "", "calls": [], "finish": None, "dialect": dialect}
    txt = h["resp"] or ""
    if h["status"] != 200:
        out["error"] = txt[:300]
        return out
    try:
        {"chat": _resp_chat, "responses": _resp_responses, "anthropic": _resp_anthropic}[dialect](txt, out)
    except Exception as e:  # noqa
        out["error"] = f"unparseable response: {type(e).__name__}: {e}"
    if txt.lstrip().startswith(("data:", "event:")) and not out.get("error"):
        err = stream_error(txt)
        if err:                     # a stream that ended in an error is a failed request, whatever it delivered before
            out["error"] = "in-stream error: " + err
    return out
