"""Aggregate conversation-level violations into findings.

A finding is (who, mechanism):
  client side  -> (framework, mechanism)          counted once per framework however many backends / topologies show it
  server side  -> (backend format, mechanism)     counted once per backend format
  rejections   -> (framework, backend format, normalised error)
  python -m conv.report [-v]   reads /bulk/agent-serving/cp/conv/*.jsonl -> conv_findings.json
"""
import collections
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import backends as B  # noqa: E402

# by design or not a defect in itself: reported, never counted
#  - raising on an injected fault is the honest outcome
#  - templates drop older reasoning at a new user turn
#  - a generation prompt that differs from how the turn is later rendered breaks prefix reuse but not meaning
INFO = {"fault:raised", "closure:old-reasoning-removed", "closure:lost-reasoning@user-boundary", "closure:turn-header-differs"}


def main():
    V = "-v" in sys.argv
    rows = []
    for fn in sorted(glob.glob(B.RUN + "/conv" + os.environ.get("TAG", "") + "/*.jsonl")):
        for l in open(fn):
            r = json.loads(l)
            if "violations" in r:
                rows.append(r)
    convs = len(rows)
    F = collections.defaultdict(lambda: {"backends": set(), "topologies": set(), "scenarios": set(), "n": 0, "ex": None, "cross": 0, "same": 0})
    cells = collections.Counter()
    for r in rows:
        cross = r["P"] != r["C"]
        cells[(r["fw"], r["topology"])] += 1
        for v in r["violations"]:
            k = v["kind"]
            if k in INFO:
                who = ("info", k)
            elif k == "rejected":
                who = ("pair", f"{r['fw']} x {v['backend']}", "rejected: " + re.sub(r"\d+", "N", v["msg"])[:90])
            elif v["side"] == "server":
                who = ("server", v.get("backend", r["P"]), k)
            else:
                who = ("client", r["fw"], k)
            f = F[who]
            f["n"] += 1
            f["backends"].add(v.get("backend") or r["P"]); f["topologies"].add(r["topology"]); f["scenarios"].add(r["scenario"])
            f["cross" if cross else "same"] += 1
            if f["ex"] is None:
                f["ex"] = {"fw": r["fw"], "topology": r["topology"], "scenario": r["scenario"], "P": r["P"], "C": r["C"], "stream": r["stream"], **v}
    out = [{"side": k[0], "who": k[1], "mechanism": k[2] if len(k) > 2 else k[1], "runs": f["n"], "backends": sorted(f["backends"]),
            "topologies": sorted(f["topologies"]), "scenarios": sorted(f["scenarios"]), "same_backend": f["same"], "cross_backend": f["cross"], "example": f["ex"]}
           for k, f in sorted(F.items(), key=lambda kv: (kv[0][0], str(kv[0][1]), -kv[1]["n"]))]
    json.dump({"conversations": convs, "cells": {f"{a}/{b}": n for (a, b), n in cells.items()}, "findings": out},
              open(B.RUN + f"/conv_findings{os.environ.get('TAG', '')}.json", "w"), indent=1, ensure_ascii=False)
    print(f"{convs} conversations; findings: " + str(dict(collections.Counter(o["side"] for o in out))))
    for side in ("client", "server", "pair", "info"):
        print(f"\n== {side}")
        for o in out:
            if o["side"] != side:
                continue
            print(f"  {str(o['who'])[:26]:26s} {o['mechanism'][:58]:58s} runs={o['runs']:5d} backends={len(o['backends']):2d} topo={','.join(o['topologies'])} scen={len(o['scenarios'])}")
            if V:
                e = o["example"]
                print("        e.g.", {k: str(x)[:110] for k, x in e.items() if k not in ("kind", "side", "call")})


if __name__ == "__main__":
    main()
