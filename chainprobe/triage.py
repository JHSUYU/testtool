"""Matrix view: for each backend and single-step schedule, what went wrong on each chain."""
import collections, glob, json, sys
RES = "/bulk/agent-serving/cp/results"
rows = []
for f in sorted(glob.glob(RES + "/*.jsonl")):
    rows += [json.loads(l) for l in open(f)][1:]
DR = ["raw", "raw-stream", "litellm", "litellm-stream", "langgraph", "langgraph-stream", "agents", "agents-stream"]
CODE = {"executed a call the model never completed": "PH", "executed with altered arguments": "AA", "executed a call nobody asked for": "XX",
        "complete call never executed": "DR", "exception": "EX", "backend rejected the history the chain built": "RJ", "runaway loop": "LP"}
def code(r, sevs=("S1",)):
    out = []
    for v in r["violations"]:
        if v["sev"] not in sevs: continue
        l = v["label"]
        c = next((c for k, c in CODE.items() if l.startswith(k)), None)
        if c is None and l.startswith("returned success"): c = "LA"
        if c is None and v["oracle"] == "template-relative": c = "TR" if v["sev"] == "S1" else "ml"
        if c and c not in out: out.append(c)
    return "+".join(out) or "."
steps = sys.argv[1].split(",")
backs = sorted({r["backend"] for r in rows})
idx = {(r["backend"], r["driver"], r["schedule"]): r for r in rows}
print("PH=executed incomplete call  AA=altered args  XX=unrequested call  DR=complete call dropped  LA=wrong/empty answer as success  EX=exception  RJ=backend 400  TR=backend rejects own history")
for st in steps:
    print(f"\n-- step {st}\n{'backend':11s}" + "".join(f"{d[:13]:>14s}" for d in DR))
    for b in backs:
        cells = [code(idx[(b, d, st)]) if (b, d, st) in idx else "n/a" for d in DR]
        if any(c not in (".", "n/a") for c in cells):
            print(f"{b:11s}" + "".join(f"{c[:13]:>14s}" for c in cells))
