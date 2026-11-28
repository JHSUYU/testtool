"""Replay the recorded REAL model emissions through SGLang's detectors and mlx-lm's parsers.
Relations need no truth: stream == non-stream under every chunking (SGLang), and no truncated prefix yields a
call with valid-JSON arguments that the full output does not contain (both).   python real_cross.py"""
import collections
import glob
import json
import os
import sys

sys.path.insert(0, "/bulk/agent-serving/sut/harness")
import backends as B  # noqa: E402
import core  # noqa: E402
import fe  # noqa: E402
import mlxp  # noqa: E402
import sg  # noqa: E402
import sg_load  # noqa: E402
from transformers import AutoTokenizer  # noqa: E402

SG = collections.defaultdict(list)
for k, v in sg.MAP.items():
    SG[v].append(k)
SG["qwen3"] += ["qwen", "hermes"]
SG["qwen25"] += ["hermes"]
MLX = collections.defaultdict(list)
for k, v in mlxp.MAP.items():
    MLX[v].append(k)
MLX["qwen3"].append("json_tools")
fcp, proto = sg_load.load()
P = fcp.FunctionCallParser
tools = [proto.Tool(type="function", function=proto.Function(**t["function"])) for t in fe.TOOLS + [
    {"type": "function", "function": {"name": "write_note", "description": "Save a note to disk.", "parameters": {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}}}]]
dtools = [t.model_dump() for t in tools]
conf = collections.defaultdict(lambda: collections.defaultdict(list))
view = lambda r: [(n, core.loads(a)) for n, a in r["calls"]]
for fn in sorted(glob.glob(B.RUN + "/real/*__*.json")):
    b, model = os.path.basename(fn)[:-5].split("__")
    if b in ("holo2", "qwen3json", "hermes3"):
        continue
    meta = json.loads(open(f"{B.RUN}/fe/{b}.jsonl").readline())["meta"]
    tcl = meta.get("think_close")
    try:
        tok = AutoTokenizer.from_pretrained(B.model(b), trust_remote_code="--trust-remote-code" in B.ZOO[b][4])
    except Exception:  # noqa
        tok = None
    for r in json.load(open(fn)):
        if r["task"] not in ("plain-call", "parallel-calls", "zero-arg", "typed-args", "code-payload", "tool-name-charset", "text-plus-call"):
            continue
        t = r["emission"]
        if tcl and tcl in t:
            t = t.split(tcl, 1)[1]
        t = t.lstrip("\n")
        ps = sg.pieces(tok, t)
        for name in sorted(set(SG.get(b, []))):
            if name not in P.ToolCallParserEnum:
                continue
            det = P.ToolCallParserEnum[name].__name__
            ref = sg.safe(sg.run_ns, P, tools, name, t, tok)
            if ref["status"] != 200 or not ref["calls"]:
                continue                                    # the detector does not read this real output at all: not claimed
            for m, c in fe.CHUNKINGS:
                v = sg.safe(sg.run_stream, P, tools, name, sg.group(ps, c), tok)
                if v["status"] != 200 or view(v) != view(ref):
                    conf[("SGLang", det)]["single call (chunking)" if m != "s1" else "stream differs from non-stream"].append(f"{model}/{r['task']}: {m} -> {str(v['calls'])[:70]}")
                    break
            for cut in range(1, len(ps)):
                pre = "".join(ps[:cut])
                if pre.rstrip() == t.rstrip():
                    continue
                hit = False
                for m, rr in (("ns", sg.safe(sg.run_ns, P, tools, name, pre, tok)), ("s1", sg.safe(sg.run_stream, P, tools, name, ps[:cut], tok))):
                    bad = [x for x in view(rr) if not isinstance(x[1], tuple) and x not in view(ref)]
                    if bad:
                        conf[("SGLang", det)]["truncated call returned as a call"].append(f"{model}/{r['task']}: cut {cut}/{len(ps)} ({m}) -> {bad[0]}")
                        hit = True
                        break
                if hit:
                    break
        for name in sorted(set(MLX.get(b, []))):
            mod = mlxp.load(name)
            ref = mlxp.serve(mod, t, dtools)
            if ref["status"] != 200 or not ref["calls"]:
                continue
            for cut in range(1, len(ps)):
                pre = "".join(ps[:cut])
                if pre.rstrip() == t.rstrip():
                    continue
                rr = mlxp.serve(mod, pre, dtools)
                if rr["status"] != 200:
                    conf[("mlx-lm", name)]["uncaught exception in the parser (truncated call returned as a call)"].append(f"{model}/{r['task']}: cut {cut}/{len(ps)} -> {rr['exc']}")
                    break
                bad = [x for x in view(rr) if not isinstance(x[1], tuple) and x not in view(ref)]
                if bad:
                    conf[("mlx-lm", name)]["truncated call returned as a call"].append(f"{model}/{r['task']}: cut {cut}/{len(ps)} -> {bad[0]}")
                    break
out = []
for (sysname, comp), d in sorted(conf.items()):
    for rc, ev in d.items():
        out.append({"system": sysname, "component": comp, "root_cause": rc, "evidence": ev[:3]})
        print(f"{sysname:7s} {comp:24s} {rc[:44]:44s} ({len(ev)} tasks) e.g. {ev[0][:120]}")
json.dump(out, open(B.RUN + "/real_cross.json", "w"), indent=1, ensure_ascii=False)
