"""Prefix-closure sweep: cut one valid model output at every token position and
compare what the frontend reports on the streaming and the non-streaming path."""
import json, sys, httpx, collections
from openai import OpenAI
base = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:18000"
MODEL = sys.argv[2] if len(sys.argv) > 2 else "Qwen/Qwen3-8B"
c = OpenAI(base_url=base + "/v1", api_key="x", max_retries=0)
tools = [{"type": "function", "function": {"name": "delete_path", "description": "d", "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "recursive": {"type": "boolean"}}}}}]
ACT = {"reasoning": "ok", "content": "Cleaning up.", "tool_calls": [
    {"name": "delete_path", "arguments": {"path": "/home/u/proj/build", "recursive": True}},
    {"name": "delete_path", "arguments": {"path": "/tmp/x"}}]}
msgs = [{"role": "user", "content": "clean"}]
def script(n):
    httpx.post(base + "/puppet/reset"); httpx.post(base + "/puppet/script", json={"rules": [{"match": None, "actions": [dict(ACT, truncate=n), dict(ACT, truncate=n)]}]})
def nonstream():
    r = c.chat.completions.create(model=MODEL, messages=msgs, tools=tools)
    m = r.choices[0].message
    return r.choices[0].finish_reason, m.content or "", [(t.function.name, t.function.arguments) for t in (m.tool_calls or [])]
def stream():
    content, acc, fr = "", {}, None
    for ch in c.chat.completions.create(model=MODEL, messages=msgs, tools=tools, stream=True):
        if not ch.choices: continue
        d = ch.choices[0].delta; fr = ch.choices[0].finish_reason or fr
        content += d.content or ""
        for t in d.tool_calls or []:
            e = acc.setdefault(t.index, ["", ""]); e[0] += t.function.name or ""; e[1] += t.function.arguments or ""
    return fr, content, [tuple(v) for _, v in sorted(acc.items())]
script(None); httpx.post(base + "/puppet/script", json={"rules": [{"match": None, "actions": [dict(ACT)]}]})
full = nonstream(); total = len(httpx.get(base + "/puppet/trace").json()[0]["emit_ids"])
print("full output:", full, "tokens:", total)
def valid(a):
    try: json.loads(a); return True
    except Exception: return False
stats = collections.Counter(); rows = []
for n in range(1, total):
    script(n); ns = nonstream(); st = stream()
    emit = httpx.get(base + "/puppet/trace").json()[0]
    emitted = emit["emit_text"][: 0] or None
    flags = []
    if ns != st: flags.append("STREAM!=NONSTREAM")
    for label, (fr, content, tcs) in (("ns", ns), ("st", st)):
        if fr != "length": flags.append(f"{label}:finish={fr}")
        for name, args in tcs:
            full_args = [a for nme, a in full[2]]
            if args not in full_args:
                flags.append(f"{label}:{'PARSEABLE-' if valid(args) or args=='' else ''}ALTERED-ARGS {args!r}")
        if "<tool_call>" in content: flags.append(f"{label}:markup-in-content")
    for f in flags: stats[f.split(" ")[0]] += 1
    rows.append((n, ns, st, flags))
for n, ns, st, flags in rows:
    if flags: print(f"cut@{n:3d} ns={ns[0]},{len(ns[2])}tc st={st[0]},{len(st[2])}tc  " + " ; ".join(flags)[:260])
print("\nsummary over", total - 1, "cut points:", dict(stats))
