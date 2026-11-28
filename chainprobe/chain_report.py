"""Whole-chain results: what do agent frameworks DO with each frontend defect, and what does the model see next turn?

  python chain_report.py      reads /bulk/agent-serving/cp/results/*.jsonl, writes chain_summary.json
"""
import collections
import glob
import json
import os
import re

import backends as B

FW = lambda d: d.replace("-stream", "")


def norm_label(l):
    l = re.sub(r"model lost: .*", lambda m: "model lost: " + m.group(0).split(": ")[1].split(" model got")[0], l)
    return l.replace(" (run failed loudly)", "").replace(" after injected fault", "")


rows, metas = [], {}
for fn in sorted(glob.glob(os.environ.get("CP_RES", B.RUN + "/results") + "/*.jsonl")):
    L = [json.loads(x) for x in open(fn)]
    if not L or not L[0].get("meta", {}).get("calibration"):
        continue
    metas[L[0]["backend"]] = L[0]
    rows += L[1:]
print(f"{len(rows)} whole-chain runs, {len(metas)} calibrated backends, {len({r['driver'] for r in rows})} chains")
# gate: a backend whose plain single call is not clean on the hand-written chain is a harness/format mismatch - not counted
badb = {r["backend"] for r in rows if r["schedule"] == "C" and r["driver"] in ("raw", "raw-stream") and (r["err"] or [v for v in r["violations"] if v["sev"] in ("S1", "S2")])}
GATE = B.RUN + "/chain_gate.json"
if any(r["driver"] in ("raw", "raw-stream") for r in rows):
    json.dump(sorted(badb), open(GATE, "w"))
elif os.path.exists(GATE):              # result set without the hand-written chain: reuse the gate of the set that has it
    badb = set(json.load(open(GATE)))
rows = [r for r in rows if r["backend"] not in badb]
print(f"gated out (baseline C not clean on the plain loop): {sorted(badb)} -> {len(rows)} runs on {len({r['backend'] for r in rows})} backends")
S = lambda r, sev: [v for v in r["violations"] if v["sev"] == sev]
print("runs with S1:", sum(1 for r in rows if S(r, "S1")), " S2:", sum(1 for r in rows if S(r, "S2")), " S3 only:", sum(1 for r in rows if not S(r, "S1") and not S(r, "S2") and S(r, "S3")))

# ---- 1. consequence of each single-step behaviour at the agent level
single = [r for r in rows if "." not in r["schedule"] and r["schedule"] != "-"]
print("\n1. agent-level outcome per model behaviour (single-step schedules; cells = backend x chain)")
print(f"{'step':5s}{'cells':>6s}{'clean':>7s}{'wrong action':>14s}{'silent loss':>13s}{'loud':>6s}")
conseq = {}
for st in sorted({r["schedule"] for r in single}):
    rs = [r for r in single if r["schedule"] == st]
    c = collections.Counter()
    for r in rs:
        labs = [v["label"] for v in S(r, "S1")]
        if any("executed" in l for l in labs):
            c["wrong action"] += 1
        elif r["err"]:
            c["loud"] += 1
        elif S(r, "S1") or S(r, "S2"):
            c["silent loss"] += 1
        else:
            c["clean"] += 1
    conseq[st] = dict(c, cells=len(rs))
    print(f"{st:5s}{len(rs):6d}{c['clean']:7d}{c['wrong action']:14d}{c['silent loss']:13d}{c['loud']:6d}")

tot = collections.Counter()
for st, c in conseq.items():
    if st in ("G", "C"):
        continue
    for k in ("wrong action", "silent loss", "loud"):
        tot[k] += c.get(k, 0)
n_bad = sum(tot.values())
print(f"   non-clean cells (all steps except the engine-error step G): {n_bad}  ->  wrong action {tot['wrong action']/n_bad:.1%}, "
      f"silent loss {tot['silent loss']/n_bad:.1%}, loud {tot['loud']/n_bad:.1%}")

# ---- 1b. propagation: turn 1 is mis-handled silently; what does turn 2 see?
first = {(r["backend"], r["driver"], r["schedule"]): r for r in single}
prop = collections.Counter()
for r in rows:
    if "." not in r["schedule"]:
        continue
    a_, b_ = r["schedule"].split(".")
    f = first.get((r["backend"], r["driver"], a_))
    if not f or f["err"] or not (S(f, "S1") or S(f, "S2")) or a_ in ("G",) or r["n_model_calls"] < 2:
        continue        # only conversations that actually reach a second model turn
    if r["err"]:
        prop["turn 2 fails loudly"] += 1
    elif any(v["oracle"] == "template-relative" and v["sev"] in ("S1", "S2") for v in r["violations"]):
        prop["corrupted history is replayed to the model in turn 2"] += 1
    elif any(v["sev"] in ("S1", "S2") and v["detail"].get("step") == b_ for v in r["violations"]):
        prop["turn 2 itself goes wrong"] += 1
    else:
        prop["no further visible effect"] += 1
print("\n1b. propagation of a silently mis-handled first turn into the second turn (two-step schedules)")
for k, n in prop.most_common():
    print(f"   {n:6d}  {n / max(1, sum(prop.values())):6.1%}  {k}")
conseq["_propagation"] = dict(prop)

# ---- 2. framework-attributed defects: (framework, label) with the number of backends it shows on
fwb = collections.defaultdict(lambda: {"backends": set(), "steps": set(), "stream": set()})
for r in rows:
    for v in r["violations"]:
        if v["sev"] not in ("S1", "S2"):
            continue
        if v["blame"] in ("framework", "frontend+framework") or v["oracle"] == "outcome":
            k = (FW(r["driver"]), norm_label(v["label"]), v["blame"])
            fwb[k]["backends"].add(r["backend"])
            fwb[k]["steps"].add(r["schedule"])
            fwb[k]["stream"].add("stream" if r["driver"].endswith("-stream") else "non-stream")
print("\n2. defects that involve the client side (framework / SDK), by framework")
out2 = []
for (fw, lab, blame), e in sorted(fwb.items(), key=lambda kv: (kv[0][0], -len(kv[1]["backends"]))):
    if len(e["backends"]) < 2:
        continue
    out2.append({"framework": fw, "label": lab, "blame": blame, "backends": len(e["backends"]), "modes": sorted(e["stream"]), "steps": sorted(e["steps"])[:12]})
    print(f"  {fw:10s} {len(e['backends']):3d} backends  [{blame:18s}] {lab[:70]:70s} {'/'.join(sorted(e['stream']))}")

# ---- 3. multi-turn: violations that only exist because a second turn replays the first
pairs = [r for r in rows if "." in r["schedule"]]
mt = collections.Counter()
for r in pairs:
    a, b = r["schedule"].split(".")
    for v in r["violations"]:
        if v["oracle"] == "template-relative" and v["sev"] in ("S1", "S2"):
            mt[(norm_label(v["label"]), v["blame"])] += 1
print(f"\n3. multi-turn (2-step schedules: {len(pairs)} runs) - next-turn prompt differs from the faithful one")
for (lab, blame), n in mt.most_common(14):
    print(f"  {n:5d}  [{blame}] {lab[:90]}")
poison = collections.defaultdict(set)
for r in rows:
    for v in r["violations"]:
        if "rejected the history" in v["label"] or "rejects the faithful history" in v["label"]:
            poison[(r["backend"], FW(r["driver"]) if "chain built" in v["label"] else "(any client)")].add(r["schedule"])
print(f"\n   session poisoning (backend rejects the conversation's own history): {len(poison)} backend x client pairs")
for (b, fw), st in sorted(poison.items())[:25]:
    print(f"     {b:12s} {fw:12s} after {sorted(st)[:8]}")
json.dump({"runs": len(rows), "backends": len({r["backend"] for r in rows}), "consequence": conseq, "client_side": out2, "multi_turn": [{"label": k[0], "blame": k[1], "runs": n} for k, n in mt.most_common()],
           "poison": [{"backend": k[0], "client": k[1], "schedules": sorted(v)} for k, v in poison.items()]},
          open(B.RUN + "/chain_summary" + os.environ.get("CP_SUM", "") + ".json", "w"), indent=1)
