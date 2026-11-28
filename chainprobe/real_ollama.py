"""Replay recorded REAL model emissions through Ollama's parsers (chunk-invariance + truncation; no hand truth)."""
import glob
import json
import os
import sys

sys.path.insert(0, "/bulk/agent-serving/sut/harness")
import backends as B  # noqa: E402
import core  # noqa: E402
import fe  # noqa: E402
import olp  # noqa: E402
import sg  # noqa: E402
from transformers import AutoTokenizer  # noqa: E402

PAR = {"qwen3": ["qwen3"], "gemma4": ["gemma4-no-thinking"], "lfm2": ["lfm2"]}
cases, meta_of = [], {}
for fn in sorted(glob.glob(B.RUN + "/real/*__*.json")):
    b, model = os.path.basename(fn)[:-5].split("__")
    if b not in PAR:
        continue
    meta = json.loads(open(f"{B.RUN}/fe/{b}.jsonl").readline())["meta"]
    tok = AutoTokenizer.from_pretrained(B.model(b))
    for r in json.load(open(fn)):
        if r["task"] not in ("plain-call", "parallel-calls", "zero-arg", "typed-args", "code-payload", "tool-name-charset"):
            continue
        t = r["emission"]
        if meta.get("think_close") and meta["think_close"] in t:
            t = t.split(meta["think_close"], 1)[1]
        t = t.lstrip("\n")
        ps = sg.pieces(tok, t)
        for p in PAR[b]:
            key = f"{p}|{model}|{r['task']}"
            meta_of[key] = len(ps)
            for m, c in fe.CHUNKINGS:
                cases.append({"id": f"{key}|{m}", "parser": p, "chunks": sg.group(ps, c)})
            for cut in range(1, len(ps)):
                if "".join(ps[:cut]).rstrip() != t.rstrip():
                    cases.append({"id": f"{key}|X{cut}", "parser": p, "chunks": ps[:cut]})
res = olp.go(cases)
out = []
V = lambda o: [(c["name"], core.loads(c["args"])) for c in o.get("calls") or []]
for key, n in meta_of.items():
    ref = res[f"{key}|s1"]
    if ref.get("err") or not ref.get("calls"):
        continue
    p, model, task = key.split("|")
    for m, _ in fe.CHUNKINGS[1:]:
        o = res[f"{key}|{m}"]
        if o.get("err") or V(o) != V(ref):
            out.append({"system": "Ollama", "component": p, "root_cause": "single call (chunking)", "evidence": [f"{model}/{task}: {m} -> {str(o.get('calls'))[:80]} {o.get('err') or ''}"]})
            break
    for cut in range(1, n):
        o = res.get(f"{key}|X{cut}")
        if not o:
            continue
        bad = [x for x in V(o) if not isinstance(x[1], tuple) and x not in V(ref)]
        if bad:
            out.append({"system": "Ollama", "component": p, "root_cause": "truncated call returned as a call", "evidence": [f"{model}/{task}: cut {cut}/{n} -> {bad[0]}"]})
            break
merged = {}
for x in out:
    k = (x["component"], x["root_cause"])
    merged.setdefault(k, dict(x, evidence=[]))["evidence"] += x["evidence"]
json.dump(list(merged.values()), open(B.RUN + "/real_ollama.json", "w"), indent=1, ensure_ascii=False)
for k, v in merged.items():
    print(k, len(v["evidence"]), "tasks; e.g.", v["evidence"][0][:150])
print(len(cases), "cases;", len(merged), "confirmed with real output")
