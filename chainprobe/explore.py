"""Explore: backends x chains x model schedules.

  python explore.py one <backend> [--drivers a,b] [--only C,M] [--pairs]   run in this process
  python explore.py all [backends...] [--pairs]                            one process per backend, parallel
Results: /bulk/agent-serving/cp/results/<backend>.jsonl
"""
import json
import os
import subprocess
import sys
import time

import backends as B

RES = os.environ.get("CP_RES", "/bulk/agent-serving/cp/results")


def one(name, drivers, only, pairs):
    import core
    import drivers as D
    be = core.Backend(B.base(name), B.model(name))
    cal = be.calibrate()
    S, meta = core.build_alphabet(be)
    meta["calibration"] = cal
    scheds = core.schedules(S) if pairs else [()] + [(k,) for k in S]
    if only:
        scheds = [s for s in scheds if all(k in only for k in s)]
    os.makedirs(RES, exist_ok=True)
    f = open(f"{RES}/{name}.jsonl", "w")
    f.write(json.dumps({"meta": meta, "backend": name, "steps": list(S)}, ensure_ascii=False) + "\n")
    t0, n = time.time(), 0
    for dn in drivers:
        try:
            run = D.make(dn, B.base(name), B.model(name))
        except Exception as e:  # noqa
            print(f"[{name}] driver {dn} failed to build: {e}", flush=True)
            continue
        for sc in scheds:
            r = core.run_one(be, run, D.EXEC, [S[k] for k in sc], "Q " + D.C("user"))
            r.update(backend=name, driver=dn, schedule="".join(k + "." for k in sc).rstrip(".") or "-")
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()
            n += 1
    print(f"[{name}] {n} runs in {time.time() - t0:.0f}s ({len(scheds)} schedules x {len(drivers)} chains; steps={list(S)})", flush=True)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    opt = {a.split("=")[0]: (a.split("=")[1] if "=" in a else True) for a in sys.argv[1:] if a.startswith("--")}
    import drivers as _D
    drv = opt["--drivers"].split(",") if "--drivers" in opt else list(_D.DRIVERS)
    only = set(opt["--only"].split(",")) if "--only" in opt else None
    if args[0] == "one":
        one(args[1], drv, only, "--pairs" in opt)
    else:
        names = args[1:] or [n for n in B.ZOO if B.alive(n)]
        extra = [a for a in sys.argv[1:] if a.startswith("--")]
        ps = [subprocess.Popen([sys.executable, __file__, "one", n] + extra, stderr=open(f"{B.RUN}/explore_{n}.err", "w")) for n in names]
        for p in ps:
            p.wait()
