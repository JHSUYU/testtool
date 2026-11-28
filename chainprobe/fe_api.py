"""API-surface equivalence: the same model output through /v1/chat/completions, /v1/responses and
/v1/messages (Anthropic) must give the same calls / text / reasoning.  Only API-SPECIFIC symptoms are kept:
those that the chat-completions endpoint does not show for the same backend, step and mode.

  python fe_api.py one <backend> | all [backends...]     -> /bulk/agent-serving/cp/api/<backend>.jsonl
  python fe_api.py report
"""
import collections
import glob
import json
import os
import subprocess
import sys

import backends as B
import core
import fe

OUT = B.RUN + "/api"
RT = [{"type": "function", "name": t["function"]["name"], "description": t["function"]["description"], "parameters": t["function"]["parameters"]} for t in fe.TOOLS]
AT = [{"name": t["function"]["name"], "description": t["function"]["description"], "input_schema": t["function"]["parameters"]} for t in fe.TOOLS]
MODES = [("ns", False, None), ("s1", True, 1), ("s3", True, 3), ("sall", True, 10 ** 6)]


def events(text):
    for block in text.split("\n\n"):
        d = [l[6:] for l in block.splitlines() if l.startswith("data: ")]
        if d and d[0].strip() != "[DONE]":
            try:
                yield json.loads(d[0])
            except Exception:  # noqa
                yield {"type": "<unparseable>"}


def view_responses_obj(o):
    v = {"content": "", "reasoning": "", "calls": []}
    for it in o.get("output") or []:
        if it.get("type") == "reasoning":
            v["reasoning"] += "".join(c.get("text") or "" for c in it.get("content") or []) + "".join(c.get("text") or "" for c in it.get("summary") or [])
        elif it.get("type") == "message":
            v["content"] += "".join(c.get("text") or "" for c in it.get("content") or [])
        elif it.get("type") == "function_call":
            v["calls"].append((it.get("name"), it.get("arguments") or ""))
    v["finish"] = "length" if o.get("status") == "incomplete" else ("tool_calls" if v["calls"] else "stop")
    v["api_status"] = o.get("status")
    return v


def responses(be, action, stream):
    be.reset([action])
    r = be.h.post(be.base + "/v1/responses", json={"model": be.model, "input": "Q", "tools": RT, "stream": stream})
    out = {"status": r.status_code, "content": "", "reasoning": "", "calls": [], "finish": None, "proto": []}
    if r.status_code != 200:
        return out
    if not stream:
        out.update(view_responses_obj(r.json()))
        return out
    calls, final, order = {}, None, []
    for ev in events(r.text):
        t = ev.get("type")
        if t == "response.output_text.delta":
            out["content"] += ev.get("delta") or ""
        elif t in ("response.reasoning_text.delta", "response.reasoning_summary_text.delta"):
            out["reasoning"] += ev.get("delta") or ""
        elif t == "response.output_item.added" and (ev.get("item") or {}).get("type") == "function_call":
            k = ev.get("output_index")
            calls[k] = {"name": ev["item"].get("name") or "", "arguments": ev["item"].get("arguments") or ""}
            order.append(k)
        elif t == "response.function_call_arguments.delta":
            k = ev.get("output_index")
            if k not in calls:
                out["proto"].append("arguments-delta-before-item-added")
                calls[k] = {"name": "", "arguments": ""}
                order.append(k)
            calls[k]["arguments"] += ev.get("delta") or ""
        elif t in ("response.completed", "response.incomplete", "response.failed"):
            final = ev.get("response") or {}
        elif t == "error" or t == "<unparseable>":
            out["proto"].append("error-event" if t == "error" else "unparseable-event")
    out["calls"] = [(calls[k]["name"], calls[k]["arguments"]) for k in order]
    if final is None:
        out["proto"].append("no-terminal-event")
        out["finish"] = "tool_calls" if out["calls"] else "stop"
    else:
        fv = view_responses_obj(final)
        out["finish"] = fv["finish"]
        if [(n, core.loads(a)) for n, a in fv["calls"]] != [(n, core.loads(a)) for n, a in out["calls"]]:
            out["proto"].append("stream-deltas-disagree-with-final-snapshot(calls)")
        if fv["content"].strip() != out["content"].strip() or fv["reasoning"].strip() != out["reasoning"].strip():
            out["proto"].append("stream-deltas-disagree-with-final-snapshot(text)")
    return out


def messages(be, action, stream):
    be.reset([action])
    r = be.h.post(be.base + "/v1/messages", json={"model": be.model, "max_tokens": 4096, "messages": [{"role": "user", "content": "Q"}], "tools": AT, "stream": stream})
    out = {"status": r.status_code, "content": "", "reasoning": "", "calls": [], "finish": None, "proto": []}
    if r.status_code != 200:
        return out
    fin = {"tool_use": "tool_calls", "end_turn": "stop", "max_tokens": "length", "stop_sequence": "stop"}
    if not stream:
        o = r.json()
        for b in o.get("content") or []:
            if b.get("type") == "text":
                out["content"] += b.get("text") or ""
            elif b.get("type") == "thinking":
                out["reasoning"] += b.get("thinking") or ""
            elif b.get("type") == "tool_use":
                out["calls"].append((b.get("name"), json.dumps(b.get("input"), ensure_ascii=False)))
        out["finish"] = fin.get(o.get("stop_reason"), o.get("stop_reason"))
        return out
    blocks, open_blocks = {}, set()
    for ev in events(r.text):
        t = ev.get("type")
        if t == "content_block_start":
            i = ev.get("index")
            if i in blocks:
                out["proto"].append("block-index-reused")
            blocks[i] = dict(ev.get("content_block") or {}, _json="")
            open_blocks.add(i)
        elif t == "content_block_delta":
            i, d = ev.get("index"), ev.get("delta") or {}
            if i not in blocks or i not in open_blocks:
                out["proto"].append("delta-outside-open-block")
                blocks.setdefault(i, {"type": {"text_delta": "text", "thinking_delta": "thinking", "input_json_delta": "tool_use"}.get(d.get("type")), "_json": ""})
            b = blocks[i]
            if d.get("type") == "text_delta":
                b["text"] = (b.get("text") or "") + (d.get("text") or "")
            elif d.get("type") == "thinking_delta":
                b["thinking"] = (b.get("thinking") or "") + (d.get("thinking") or "")
            elif d.get("type") == "input_json_delta":
                b["_json"] += d.get("partial_json") or ""
        elif t == "content_block_stop":
            open_blocks.discard(ev.get("index"))
        elif t == "message_delta":
            sr = (ev.get("delta") or {}).get("stop_reason")
            out["finish"] = fin.get(sr, sr)
        elif t == "error" or t == "<unparseable>":
            out["proto"].append("error-event" if t == "error" else "unparseable-event")
    if open_blocks:
        out["proto"].append("block-never-closed")
    for i in sorted(k for k in blocks if k is not None):
        b = blocks[i]
        if b.get("type") == "text":
            out["content"] += b.get("text") or ""
        elif b.get("type") == "thinking":
            out["reasoning"] += b.get("thinking") or ""
        elif b.get("type") == "tool_use":
            out["calls"].append((b.get("name"), b["_json"] if b["_json"] else json.dumps(b.get("input") or {})))
    return out


def one(name):
    be = core.Backend(B.base(name), B.model(name))
    os.makedirs(OUT, exist_ok=True)
    f = open(f"{OUT}/{name}.jsonl", "w")
    if not be.calibrate():
        return
    S, meta = fe.build(be)
    markup = [m for m in (meta["open"], meta["close"], meta.get("think_open"), meta.get("think_close")) if m]
    f.write(json.dumps({"backend": name, "tool_parser": B.ZOO[name][2], "reasoning_parser": B.ZOO[name][3],
                        "steps": {k: v["family"] for k, v in S.items() if v["cls"] == "legit"}}) + "\n")
    n = 0
    for k, st in S.items():
        if st["cls"] != "legit" or st["family"] == "schema-spelling":
            continue
        for mode, stream, chunks in MODES:
            a = dict(st["action"])
            if chunks:
                a["chunks"] = chunks
            base = set(fe.check(st, fe.ask(be, a, stream), markup))
            for api, fn in (("responses", responses), ("messages", messages)):
                r = fn(be, a, stream)
                r.setdefault("ids", [])
                sy = set(fe.check(st, r, markup))
                own = sorted(sy - base)
                if own:
                    f.write(json.dumps({"api": api, "step": k, "mode": mode, "symptoms": own, "chat": sorted(base), "calls": r["calls"],
                                        "content": r["content"][:160], "reasoning": r["reasoning"][:100], "finish": r["finish"]}, ensure_ascii=False) + "\n")
                    n += 1
    # truncation: how does each API report a cut-off call?
    if "C" in S:
        be.reset([S["C"]["action"]])
        fe.ask(be, S["C"]["action"], False)
        n_tok = be.trace()[-1]["n_emit"] - 1
        for cut in sorted({max(1, n_tok // 3), max(1, n_tok // 2), max(1, (3 * n_tok) // 4), max(1, n_tok - 2)}):
            for mode, stream, chunks in MODES[:2]:
                a = dict(S["C"]["action"], truncate=cut)
                chat = fe.ask(be, a, stream)
                for api, fn in (("responses", responses), ("messages", messages)):
                    r = fn(be, a, stream)
                    sy = []
                    if r["status"] != 200:
                        sy.append(f"http-{r['status']}")
                    elif r["finish"] != "length":
                        sy.append(f"truncation-not-reported(finish={r['finish']})")
                    cc = [(x, core.loads(y)) for x, y in chat["calls"]]
                    rc = [(x, core.loads(y)) for x, y in r["calls"]]
                    if r["status"] == 200 and rc != cc and any(not isinstance(y, tuple) for _, y in rc):
                        sy.append("truncated-call-differs-from-chat-endpoint")
                    if sy:
                        f.write(json.dumps({"api": api, "step": "X", "mode": mode, "cut": cut, "symptoms": sy, "chat": chat["calls"], "calls": r["calls"],
                                            "finish": r["finish"], "content": r["content"][:120], "reasoning": ""}, ensure_ascii=False) + "\n")
                        n += 1
    print(f"[{name}] {n} API-specific records", flush=True)


def report():
    cells = collections.defaultdict(lambda: {"backends": set(), "steps": set(), "ex": None, "parsers": set()})
    nb = 0
    for fn in sorted(glob.glob(OUT + "/*.jsonl")):
        L = [json.loads(x) for x in open(fn)]
        if not L:
            continue
        nb += 1
        for r in L[1:]:
            fam = "truncated-call" if r["step"] == "X" else L[0]["steps"].get(r["step"], r["step"])
            for s in r["symptoms"]:
                k = (r["api"], "stream" if r["mode"] != "ns" else "non-stream", s)
                c = cells[k]
                c["backends"].add(L[0]["backend"]); c["steps"].add(fam); c["parsers"].add(L[0]["tool_parser"])
                c["ex"] = c["ex"] or dict(r, backend=L[0]["backend"])
    out = []
    print(f"{nb} backends")
    for (api, path, s), c in sorted(cells.items(), key=lambda kv: (kv[0][0], -len(kv[1]["backends"]))):
        out.append({"api": api, "path": path, "symptom": s, "n_backends": len(c["backends"]), "backends": sorted(c["backends"]), "families": sorted(c["steps"]), "example": c["ex"]})
        print(f"  {api:10s} {path:10s} {len(c['backends']):3d} backends  {s[:60]:60s} families={sorted(c['steps'])[:5]}")
    json.dump(out, open(B.RUN + "/api_findings.json", "w"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    if sys.argv[1] == "one":
        one(sys.argv[2])
    elif sys.argv[1] == "report":
        report()
    else:
        names = sys.argv[2:] or [n for n in B.ZOO if B.alive(n)]
        os.makedirs(OUT, exist_ok=True)
        ps = []
        for n in names:
            ps.append(subprocess.Popen([sys.executable, __file__, "one", n], stderr=open(f"{OUT}/{n}.err", "w")))
            if len(ps) >= 20:
                for p in ps:
                    p.wait()
                ps = []
        for p in ps:
            p.wait()
