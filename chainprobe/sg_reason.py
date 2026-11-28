"""SGLang reasoning detectors composed with the tool detectors, as the chat serving layer does
(reasoning parser first, tool parser on what it calls normal text).   python sg_reason.py -> sg_reason_bugs.json"""
import collections
import json
import os
import sys

sys.path.insert(0, "/bulk/agent-serving/sut/harness")
import backends as B  # noqa: E402
import core  # noqa: E402
import fe  # noqa: E402
import sg  # noqa: E402
import sg_load  # noqa: E402

# SGLang reasoning model type -> (our backend, SGLang tool parser or None)
MAP = {"qwen3": ("qwen3", "qwen"), "glm45": ("glm45", "glm45"), "kimi_k2": ("kimik25", "kimi_k2"), "kimi_k3": ("kimik3", "kimi_k3"),
       "minimax": ("minimaxm2", "minimax-m2"), "minimax-m3": ("minimaxm3", "minimax-m3"), "deepseek-v4": ("deepseekv4", "deepseekv4"),
       "deepseek-v41": ("deepseekv41", "deepseekv41"), "deepseek-v3": ("deepseekv31", "deepseekv31"), "step3p5": ("step3p5", "step3p5"),
       "gemma4": ("gemma4", "gemma4"), "granite_thinking_parser": ("granite42", None), "nemotron_3": ("nemotron3", "qwen3_coder"),
       "poolside_v1": ("laguna", "poolside_v1"), "muse": ("museglimmer", "muse"), "beam": ("beam", "beam"), "apertus2509": ("apertus", "apertus2509"),
       "response_template": ("kolibri1", "response_template"), "hunyuan": ("hy3", None), "gpt-oss": ("gptoss", "gpt-oss")}
FAMS = {"reasoning+answer", "reasoning+call", "reasoning+text+call", "reasoning+parallel", "prose-mentions-think-tag",
        "reasoning-mentions-think-tag", "think-tag-in-arg", "reasoning-only", "json-in-reasoning"}
RC = {"reasoning+answer": "reasoning/text/call composition", "reasoning+call": "reasoning/text/call composition", "reasoning+text+call": "reasoning/text/call composition",
      "reasoning+parallel": "reasoning/text/call composition", "prose-mentions-think-tag": "think delimiter after reasoning ended",
      "think-tag-in-arg": "think delimiter after reasoning ended", "reasoning-mentions-think-tag": "think open tag inside reasoning",
      "reasoning-only": "reasoning-only output", "json-in-reasoning": "JSON text inside reasoning"}

if __name__ == "__main__":
    from transformers import AutoTokenizer
    fcp, proto = sg_load.load()
    import importlib
    RP = importlib.import_module("sglang.srt.parser.reasoning_parser").ReasoningParser
    P = fcp.FunctionCallParser
    tools = [proto.Tool(type="function", function=proto.Function(**t["function"])) for t in fe.TOOLS]
    rows, status = [], {}
    for mt, (bname, tp) in MAP.items():
        if not B.alive(bname):
            status[mt] = "backend not running"
            continue
        be = core.Backend(B.base(bname), B.model(bname))
        if not be.calibrate():
            status[mt] = "format source not calibrated"
            continue
        S, meta = fe.build(be)
        if not meta.get("think_close"):
            status[mt] = "no reasoning format derived"
            continue
        try:
            tok = AutoTokenizer.from_pretrained(B.model(bname), trust_remote_code="--trust-remote-code" in B.ZOO[bname][4])
        except Exception:  # noqa
            tok = None
        base = (be.h.post(be.base + "/puppet/wire", json={"content": "x"}).json() or {}).get("base") or ""
        force = bool(meta.get("think_open")) and base.rstrip().endswith(meta["think_open"])
        eos = meta["eos"] or ""
        markup = [m for m in (meta["open"], meta["close"], meta.get("think_open"), meta.get("think_close")) if m]

        def mk():
            try:
                return RP(model_type=mt, stream_reasoning=True, force_reasoning=force, tokenizer=tok)
            except TypeError:
                return RP(model_type=mt, stream_reasoning=True, force_reasoning=force)

        def ns(text):
            r, n = mk().parse_non_stream(text)
            out = sg.run_ns(P, tools, tp, n or "", tok) if tp else {"status": 200, "content": n or "", "calls": [], "finish": "stop", "proto": [], "ids": []}
            out["reasoning"] = r or ""
            return out

        def st(chunks):
            rp = mk()
            p = P(tools, tp, tokenizer=tok) if tp else None
            reasoning, content, acc, order = "", "", {}, []

            def feed(normal, end=False):
                nonlocal content
                if p is None:
                    content += normal or ""
                    return
                res = [p.parse_stream_chunk(normal)] if normal else []
                if end:
                    res.append(p.parse_stream_end())
                for nt, calls in res:
                    content += nt or ""
                    for c in calls:
                        if c.tool_index not in acc:
                            acc[c.tool_index] = {"name": "", "arguments": ""}
                            order.append(c.tool_index)
                        if c.name:
                            acc[c.tool_index]["name"] = c.name
                        acc[c.tool_index]["arguments"] += c.parameters or ""
            for ch in chunks:
                r, n = rp.parse_stream_chunk(ch)
                reasoning += r or ""
                feed(n)
            r, n = rp.parse_stream_end()
            reasoning += r or ""
            feed(n, end=True)
            calls = [(acc[i]["name"], acc[i]["arguments"]) for i in order]
            return {"status": 200, "content": content, "reasoning": reasoning, "calls": calls, "finish": "tool_calls" if calls else "stop", "proto": [], "ids": []}

        def text_of(s_):
            w = be.wire(s_["action"])
            return None if w is None else (w.split(eos)[0] if eos and eos in w else w)

        def safe(fn, *a):
            try:
                return fn(*a)
            except Exception as e:  # noqa
                return {"status": 500, "content": "", "reasoning": "", "calls": [], "finish": None, "proto": [], "ids": [], "exc": f"{type(e).__name__}: {str(e)[:100]}"}

        gate = {}
        for k in ("RO", "PL"):
            if k in S:
                t = text_of(S[k])
                gate[k] = (fe.check(S[k], safe(ns, t), markup), fe.check(S[k], safe(st, sg.pieces(tok, t)), markup))
        ok_ns, ok_s = all(not g[0] for g in gate.values()), all(not g[1] for g in gate.values())
        status[mt] = f"force_reasoning={force}; ns {'ok' if ok_ns else 'BASELINE FAILS ' + str({k: g[0] for k, g in gate.items() if g[0]})[:90]}; stream {'ok' if ok_s else 'BASELINE FAILS ' + str({k: g[1] for k, g in gate.items() if g[1]})[:90]}"
        print(f"[{mt:24s} <- {bname:11s} tool={tp}] {status[mt]}", flush=True)
        for k, s_ in S.items():
            if s_["cls"] != "legit" or s_["family"] not in FAMS or (not tp and s_["truth"]["calls"]):
                continue
            t = text_of(s_)
            if not t:
                continue
            ps = sg.pieces(tok, t)
            runs = ([("ns", safe(ns, t))] if ok_ns else []) + ([(m, safe(st, sg.group(ps, c))) for m, c in (("s1", 1), ("s3", 3), ("s8", 8), ("sall", 10 ** 6))] if ok_s else [])
            for mode, r in runs:
                sy = fe.check(s_, r, markup) if r["status"] == 200 else ["exception:" + r["exc"].split(":")[0]]
                if sy:
                    rows.append({"model_type": mt, "tool_parser": tp, "backend": bname, "step": k, "family": s_["family"], "mode": mode, "symptoms": sy,
                                 "calls": r["calls"], "content": r["content"][:140], "reasoning": r["reasoning"][:100], "text": t[:260]})
    RPm = importlib.import_module("sglang.srt.parser.reasoning_parser").ReasoningParser.DetectorMap
    cons = collections.defaultdict(lambda: {"paths": set(), "families": set(), "ex": None, "symptoms": collections.Counter()})
    for r in rows:
        c = cons[(RPm[r["model_type"]].__name__ + (" x " + P.ToolCallParserEnum[r["tool_parser"]].__name__ if r["tool_parser"] and r["family"] not in ("reasoning+answer", "prose-mentions-think-tag", "reasoning-mentions-think-tag", "reasoning-only") else ""), RC[r["family"]])]
        c["paths"].add("non-stream" if r["mode"] == "ns" else "stream"); c["families"].add(r["family"]); c["symptoms"].update(r["symptoms"]); c["ex"] = c["ex"] or r
    out = [{"detector": k[0], "root_cause": k[1], "paths": sorted(v["paths"]), "families": sorted(v["families"]), "symptoms": dict(v["symptoms"]), "example": v["ex"]} for k, v in sorted(cons.items())]
    json.dump({"status": status, "bugs": out}, open(B.RUN + "/sg_reason_bugs.json", "w"), indent=1, ensure_ascii=False)
    print(f"\nSGLang reasoning: {len(rows)} failing records; candidates: {len(out)}")
    for o in out:
        ex = o["example"]
        print(f"  {o['detector'][:52]:52s} | {o['root_cause'][:38]:38s} {'/'.join(p[:3] for p in o['paths'])} {list(o['symptoms'])[:3]} | {ex['step']} {ex['mode']} content={ex['content'][:50]!r} reas={ex['reasoning'][:30]!r} calls={str(ex['calls'])[:50]}")
