"""Second system under test: SGLang's tool-call detectors (v0.5.23), driven directly with model output text.

The behaviours, their wire text and the truth come from the same machinery as for vLLM (the puppet backend of
the same model family renders the model's native format).  The SGLang detector is then called exactly as its
chat serving layer calls it: has_tool_call + parse_non_stream for non-stream, parse_stream_chunk per engine
step + parse_stream_end for stream.

  python sg.py             -> /bulk/agent-serving/cp/sg.json + summary
"""
import collections
import json
import os
import re
import sys

sys.path.insert(0, "/bulk/agent-serving/sut/harness")
import backends as B  # noqa: E402
import core  # noqa: E402
import fe  # noqa: E402
import sg_load  # noqa: E402

os.environ.setdefault("HF_HOME", B.HF)
os.environ.setdefault("HF_HUB_OFFLINE", "1")

# SGLang parser name -> our backend of the same model family (source of the native format and the tokenizer)
MAP = {"hermes": "hermes3", "qwen25": "qwen25", "qwen": "qwen3", "qwen3_coder": "qwen3coder", "deepseekv3": "deepseekv3",
       "deepseekv31": "deepseekv31", "deepseekv32": "deepseekv32", "deepseekv4": "deepseekv4", "deepseekv41": "deepseekv41",
       "glm45": "glm45", "glm47": "glm47", "gpt-oss": "gptoss", "kimi_k2": "kimik2", "kimi_k3": "kimik3", "lfm2": "lfm2",
       "llama3": "llama33", "minicpm5": "minicpm5", "mistral": "magistral", "muse": "museglimmer", "poolside_v1": "laguna",
       "pythonic": "llama4py", "step3p5": "step3p5", "minimax-m2": "minimaxm2", "minimax-m3": "minimaxm3", "hunyuan": "hunyuana13b",
       "gemma4": "gemma4", "apertus2509": "apertus", "beam": "beam", "interns1": "internlm25", "response_template": "kolibri1",
       "inkling": "inkling", "step3": "step3"}
SKIP_FAMILIES = fe_reasoning = {"reasoning+answer", "reasoning+call", "reasoning+text+call", "reasoning+parallel", "reasoning-mentions-call",
                                "prose-mentions-think-tag", "reasoning-mentions-think-tag", "think-tag-in-arg",
                                "truncated-inside-reasoning", "reasoning-only", "json-in-reasoning"}
SKIP_FAMILIES = fe_reasoning | {"schema-spelling"}      # schema-spelling needs the request path of the vLLM frontend


def pieces(tok, text):
    """Split text the way the engine would deliver it: one piece per token."""
    try:
        enc = tok(text, add_special_tokens=False, return_offsets_mapping=True)
        out, last = [], 0
        for a, b in enc["offset_mapping"]:
            if b > last:
                out.append(text[last:b])
                last = b
        if last < len(text):
            out.append(text[last:])
        if "".join(out) == text and len(out) > 1:
            return out
    except Exception:  # noqa
        pass
    return re.findall(r"\s*\S{1,4}|\s+$", text) or [text]


def group(ps, chunks):
    out, i, k = [], 0, 0
    while i < len(ps):
        n = chunks if isinstance(chunks, int) else (chunks[k] if k < len(chunks) else 1)
        out.append("".join(ps[i:i + n]))
        i += n
        k += 1
    return out


def run_ns(P, tools, name, text, tok):
    p = P(tools, name, tokenizer=tok)
    if not p.has_tool_call(text):
        return {"status": 200, "content": text, "reasoning": "", "calls": [], "finish": "stop", "proto": [], "ids": []}
    normal, calls = p.parse_non_stream(text)
    if not calls:
        return {"status": 200, "content": normal, "reasoning": "", "calls": [], "finish": "stop", "proto": [], "ids": []}
    return {"status": 200, "content": normal or "", "reasoning": "", "calls": [(c.name, c.parameters) for c in calls],
            "finish": "tool_calls", "proto": [], "ids": []}


def run_stream(P, tools, name, chunks, tok):
    p = P(tools, name, tokenizer=tok)
    content, acc, order = "", {}, []
    for ch in list(chunks) + [None]:
        normal, calls = p.parse_stream_chunk(ch) if ch is not None else p.parse_stream_end()
        content += normal or ""
        for c in calls:
            if c.tool_index not in acc:
                acc[c.tool_index] = {"name": "", "arguments": ""}
                order.append(c.tool_index)
            if c.name:
                acc[c.tool_index]["name"] = c.name
            acc[c.tool_index]["arguments"] += c.parameters or ""
    calls = [(acc[i]["name"], acc[i]["arguments"]) for i in order]
    return {"status": 200, "content": content, "reasoning": "", "calls": calls, "finish": "tool_calls" if calls else "stop", "proto": [], "ids": []}


def safe(fn, *a):
    try:
        return fn(*a)
    except Exception as e:  # noqa
        return {"status": 500, "content": "", "reasoning": "", "calls": [], "finish": None, "proto": [], "ids": [], "exc": f"{type(e).__name__}: {str(e)[:120]}"}


if __name__ == "__main__":
    from transformers import AutoTokenizer
    fcp, proto = sg_load.load()
    P = fcp.FunctionCallParser
    tools = [proto.Tool(type="function", function=proto.Function(**t["function"])) for t in fe.TOOLS]
    rows, status = [], {}
    for sg_name, bname in MAP.items():
        if sg_name not in P.ToolCallParserEnum or not B.alive(bname):
            status[sg_name] = "backend not running"
            continue
        be = core.Backend(B.base(bname), B.model(bname))
        if not be.calibrate():
            status[sg_name] = "format source not calibrated"
            continue
        S, meta = fe.build(be)
        try:
            tok = AutoTokenizer.from_pretrained(B.model(bname), trust_remote_code="--trust-remote-code" in B.ZOO[bname][4])
        except Exception:  # noqa
            tok = None
        eos, tcl = meta["eos"] or "", meta.get("think_close")
        markup = [m for m in (meta["open"], meta["close"]) if m]

        def text_of(st):
            w = st["action"]["raw"] if "raw" in st["action"] else be.wire(st["action"])
            if w is None:
                return None
            w = w.split(eos)[0] if eos and eos in w else w
            if tcl and tcl in w and st["family"] not in SKIP_FAMILIES:      # drop the (always-think) reasoning block: tool detector only
                w = w.split(tcl, 1)[1]
            return w.lstrip("\n")

        det = P.ToolCallParserEnum[sg_name].__name__
        # gate: the plain call and the plain answer must be read correctly in both paths
        gate = {}
        for k in ("C", "PL"):
            if k not in S:
                continue
            t = text_of(S[k])
            ps = pieces(tok, t)
            gate[k] = (fe.check(S[k], safe(run_ns, P, tools, sg_name, t, tok), markup), fe.check(S[k], safe(run_stream, P, tools, sg_name, ps, tok), markup))
        ok_ns = all(not g[0] for g in gate.values())
        ok_s = all(not g[1] for g in gate.values())
        status[sg_name] = f"ns {'ok' if ok_ns else 'BASELINE FAILS ' + str({k: g[0] for k, g in gate.items() if g[0]})}; stream {'ok' if ok_s else 'BASELINE FAILS ' + str({k: g[1] for k, g in gate.items() if g[1]})}"
        for k, st in S.items():
            if st["cls"] != "legit" or st["family"] in SKIP_FAMILIES:
                continue
            t = text_of(st)
            if not t:
                continue
            ps = pieces(tok, t)
            runs = [("ns", safe(run_ns, P, tools, sg_name, t, tok))] if ok_ns else []
            if ok_s:
                runs += [(m, safe(run_stream, P, tools, sg_name, group(ps, c), tok)) for m, c in fe.CHUNKINGS + [(f"sr{i}", fe.rand_chunks(i)) for i in (1, 2, 3)]]
            for mode, r in runs:
                sy = fe.check(st, r, markup) if r["status"] == 200 else ["exception:" + r["exc"].split(":")[0]]
                if sy:
                    rows.append({"parser": sg_name, "detector": det, "backend": bname, "step": k, "family": st["family"], "mode": mode, "symptoms": sy,
                                 "calls": r["calls"], "content": r["content"][:160], "text": t[:300]})
        # truncation sweep on the plain call
        for k in ("C", "N", "W"):
            if k not in S:
                continue
            t = text_of(S[k])
            ps = pieces(tok, t)
            truth = [(n, a) for n, a in S[k]["truth"]["calls"]]
            for cut in range(1, len(ps)):
                pre = "".join(ps[:cut])
                if pre.rstrip() == t.rstrip():
                    continue
                for mode, r in ([("ns", safe(run_ns, P, tools, sg_name, pre, tok))] if ok_ns else []) + ([("s1", safe(run_stream, P, tools, sg_name, ps[:cut], tok))] if ok_s else []):
                    for cn, ca in [(n, core.loads(a)) for n, a in r["calls"]]:
                        if not isinstance(ca, tuple) and (cn, ca) not in truth:
                            rows.append({"parser": sg_name, "detector": det, "backend": bname, "step": k, "family": "truncated-call", "mode": mode,
                                         "symptoms": ["partial-call-returned-with-valid-json-args"], "calls": r["calls"], "content": "", "text": pre[-80:], "cut": f"{cut}/{len(ps)}"})
                            break
        print(f"[{sg_name:18s} <- {bname:12s}] {status[sg_name]}", flush=True)
    json.dump({"status": status, "rows": rows}, open(B.RUN + f"/sg{os.environ.get('TAG', '')}.json", "w"), indent=1, ensure_ascii=False)
    # ---- dedup: detector class x root-cause class
    RC = {"close-tag-in-arg": "tool delimiter inside an argument", "open-tag-in-arg": "tool delimiter inside an argument", "call-like-payload-in-arg": "tool delimiter inside an argument",
          "prose-mentions-open-tag": "tool delimiter in prose", "prose-mentions-close-tag": "tool delimiter in prose", "json-in-prose": "tool delimiter in prose",
          "truncated-call": "truncated call returned as a call", "typed-args": "argument type fidelity", "string-looks-typed": "argument type fidelity",
          "whitespace-in-arg": "argument whitespace fidelity", "unicode-escapes": "argument escaping", "code-payload": "argument escaping", "long-arg": "argument escaping",
          "zero-arg": "zero-argument call", "single-call": "single call (chunking)", "parallel-calls": "multiple calls", "duplicate-calls": "multiple calls",
          "text-plus-call": "text next to a call", "tool-name-charset": "tool name characters", "plain-answer": "plain answer"}
    cons = collections.defaultdict(lambda: {"paths": set(), "families": set(), "ex": None, "symptoms": collections.Counter()})
    chunk_broken = {r["detector"] for r in rows if r["family"] == "single-call"}
    nsfam = {(r["detector"], r["family"]) for r in rows if r["mode"] == "ns"}
    # A truncation finding needs a step whose complete output is handled correctly; otherwise the difference from the
    # truth comes from another defect (type or whitespace fidelity), not from the cut.
    bad_steps = {(r["detector"], r["step"]) for r in rows if r["family"] != "truncated-call"}
    rows = [r for r in rows if not (r["family"] == "truncated-call" and (r["detector"], r["step"]) in bad_steps)]
    for r in rows:
        rc = RC.get(r["family"], r["family"])
        if rc == "argument escaping" and set(r["symptoms"]) <= {"arg-whitespace-changed"}:
            rc = "argument whitespace fidelity"        # the payload only lost leading/trailing whitespace: same root cause
        if r["detector"] in chunk_broken and r["mode"] != "ns" and (r["detector"], r["family"]) not in nsfam:
            rc = "single call (chunking)"
        c = cons[(r["detector"], rc)]
        c["paths"].add("non-stream" if r["mode"] == "ns" else "stream"); c["families"].add(r["family"])
        c["symptoms"].update(r["symptoms"]); c["ex"] = c["ex"] or r
    out = [{"detector": k[0], "root_cause": k[1], "paths": sorted(v["paths"]), "families": sorted(v["families"]), "symptoms": dict(v["symptoms"]), "example": v["ex"]}
           for k, v in sorted(cons.items())]
    json.dump(out, open(B.RUN + f"/sg_bugs{os.environ.get('TAG', '')}.json", "w"), indent=1, ensure_ascii=False)
    tested = [k for k, v in status.items() if "ok" in v]
    print(f"\nSGLang: {len(tested)} parsers with at least one clean baseline path; {len(rows)} failing records; "
          f"candidates (detector class x root cause): {len(out)} on {len({o['detector'] for o in out})} detectors")
    for rc, n in collections.Counter(o["root_cause"] for o in out).most_common():
        print(f"  {n:3d}  {rc}")
