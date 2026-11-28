"""Summarise exploration results: backend health, violation clusters, stream-vs-non-stream divergence."""
import collections
import glob
import json
import sys

RES = "/bulk/agent-serving/cp/results"
rows, metas = [], {}
for f in sorted(glob.glob(RES + "/*.jsonl")):
    for l in open(f):
        r = json.loads(l)
        if "meta" in r:
            metas[r["backend"]] = r
        else:
            rows.append(r)
sevs = sys.argv[1].split(",") if len(sys.argv) > 1 else ["S1", "S2"]
drivers = sorted({r["driver"] for r in rows})
backs = sorted(metas)
print(f"{len(rows)} runs, {len(backs)} backends, {len(drivers)} chains\n")

# 1. health: does the plain call round-trip on the simplest chain?
print("== backend health (schedule C on raw loop: call parsed, executed, answer returned)")
bad = set()
for b in backs:
    r = next((x for x in rows if x["backend"] == b and x["driver"] == "raw" and x["schedule"] == "C"), None)
    ok = r and not r["err"] and len(r["exec"]) == 1 and not [v for v in r["violations"] if v["sev"] == "S1"]
    if not ok:
        bad.add(b)
        why = (r["err"] or "; ".join(v["label"] for v in r["violations"] if v["sev"] == "S1"))[:110] if r else "no run"
        print(f"  {b:11s} BROKEN at baseline: {why}")
print(f"  healthy: {', '.join(b for b in backs if b not in bad)}\n")

# 2. clusters
cl = collections.defaultdict(lambda: {"runs": 0, "b": collections.Counter(), "d": collections.Counter(), "s": collections.Counter(), "ex": None})
for r in rows:
    if r["backend"] in bad:
        continue
    seen = set()
    for v in r["violations"]:
        if v["sev"] not in sevs:
            continue
        key = (v["sev"], v["oracle"], v["label"], v["blame"], v["detail"].get("step", r["schedule"]))
        if key in seen:
            continue
        seen.add(key)
        c = cl[key]
        c["runs"] += 1
        c["b"][r["backend"]] += 1
        c["d"][r["driver"]] += 1
        c["s"][r["schedule"]] += 1
        if c["ex"] is None or len(r["schedule"]) < len(c["ex"][0]):
            c["ex"] = (r["schedule"], r["backend"], r["driver"], v["detail"])
print(f"== violation clusters {sevs} on healthy backends (sev | oracle | label | blame | step)")
for key, c in sorted(cl.items(), key=lambda kv: (kv[0][0], -len(kv[1]["b"]), -kv[1]["runs"])):
    print(f"{key[0]} [{key[4]:3s}] {key[2][:70]:70s} blame={key[3]:18s} runs={c['runs']:4d} backends={len(c['b']):2d} chains={len(c['d'])}")
    if "-v" in sys.argv:
        print(f"      backends: {dict(c['b'])}\n      chains: {dict(c['d'])}\n      e.g. {c['ex'][1]}/{c['ex'][2]} schedule {c['ex'][0]}: {json.dumps(c['ex'][3], ensure_ascii=False)[:330]}")

# 3. frontend-only metamorphic relation: streaming vs non-streaming response for the same emission
print("\n== frontend stream != non-stream (same model emission, raw client, first step)")
idx = {(r["backend"], r["driver"], r["schedule"]): r for r in rows}
for b in backs:
    if b in bad:
        continue
    diff = []
    for st in metas[b]["steps"]:
        a, s = idx.get((b, "raw", st)), idx.get((b, "raw-stream", st))
        if not a or not s or not a["resps"] or not s["resps"] or not a["resps"][0] or not s["resps"][0]:
            continue
        ra, rs = a["resps"][0], s["resps"][0]
        fa = (ra["finish"], [tuple(c) for c in ra["calls"]], ra["content"].strip(), ra["status"])
        fs = (rs["finish"], [tuple(c) for c in rs["calls"]], rs["content"].strip(), rs["status"])
        if fa != fs:
            diff.append(st)
    print(f"  {b:11s} {len(diff):2d}/{len(metas[b]['steps'])} step types differ: {' '.join(diff)}")
