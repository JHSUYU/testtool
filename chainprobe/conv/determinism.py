"""Run a random sample of jobs a second time and compare the violations, conversation by conversation.

  python -m conv.determinism [N]      (jobs whose client runs in this interpreter; results merge into conv_determinism.json)
"""
import glob
import json
import os
import random
import sys

os.environ["TAG"] = "_det"          # the second run writes to its own directory
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import backends as B  # noqa: E402

from . import run as R  # noqa: E402

FIRST = B.RUN + "/conv"
OUTF = B.RUN + "/conv_determinism.json"


def sig(path):
    """scenario -> sorted violation signatures (what was violated, where; not the excerpts)."""
    out = {}
    for l in open(path):
        r = json.loads(l)
        if "scenario" not in r:
            continue
        if "violations" not in r:
            out[r["scenario"]] = ["harness"]
            continue
        out[r["scenario"]] = sorted(json.dumps([v["kind"], v.get("agent"), v.get("turn"), v.get("backend"), v.get("call")]) for v in r["violations"])
    return out


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 150
    mine = set(R.available())
    if len(sys.argv) > 2:                # only these clients (an interpreter may hold another version of a framework)
        mine &= set(sys.argv[2].split(","))
    files = sorted(f for f in glob.glob(FIRST + "/*.jsonl") if os.path.basename(f).split("__")[0] in mine and sig(f))
    random.Random(20261125).shuffle(files)
    res = json.load(open(OUTF)) if os.path.exists(OUTF) else {"results": {}}
    for f in files[:n]:
        name = os.path.basename(f)[:-6]
        if name in res["results"]:
            continue
        fw, topo, p, c, mode = name.split("__")
        R.one(fw, topo, p, c, mode.startswith("s"), mode.endswith("c"))
        a, b = sig(f), sig(f"{B.RUN}/conv_det/{name}.jsonl")
        diff = sorted(s for s in set(a) | set(b) if a.get(s) != b.get(s))
        res["results"][name] = diff
    res["jobs"] = len(res["results"])
    res["same"] = sum(not d for d in res["results"].values())
    res["conversations"] = res.get("conversations", 0) + sum(len(sig(f)) for f in files[:n])
    json.dump(res, open(OUTF, "w"), indent=1)
    print("jobs", res["jobs"], "identical", res["same"], "different:", {k: v for k, v in res["results"].items() if v})


if __name__ == "__main__":
    main()
