"""Compare candidates across versions of each system (run stage3 first: older releases and upstream main).

  still on main   = candidates of the tested release that the same tests also report on upstream main
  fixed since     = candidates reported on an older release that are absent from the tested release and from main
  fixed on main   = candidates of the tested release that are absent from main
  python versions.py   -> /bulk/agent-serving/cp/versions.json
"""
import json

import backends as B

R = B.RUN


def load(p):
    try:
        return json.load(open(p))
    except Exception:  # noqa
        return None


def keys(d, kind):
    if d is None:
        return None
    if kind == "vllm":
        return {(x["component"], x["root_cause"]) for x in d if not x["root_cause"].startswith("AMBIG")}
    if kind == "sg":
        return {(x["detector"], x["root_cause"]) for x in d}
    rows = d.get("bugs", []) if isinstance(d, dict) else d
    return {(x["parser"], x["root_cause"]) for x in rows if x["root_cause"] not in ("json-in-reasoning", "reasoning-only", "truncated-inside-reasoning")}


SPEC = {"vLLM": ("vllm", "fe_bugs_conservative{}.json", ["_0300"]), "SGLang": ("sg", "sg_bugs{}.json", ["_0515", "_0520"]),
        "mlx-lm": ("mlx", "mlx_bugs{}.json", ["_0313"]), "Ollama": ("ol", "ollama_bugs{}.json", ["_0340", "_0402"])}
out, hist_total, onmain_total = {}, 0, 0
for name, (kind, pat, olds) in SPEC.items():
    cur, main = keys(load(R + "/" + pat.format("")), kind), keys(load(R + "/" + pat.format("_main")), kind)
    e = {"current": len(cur) if cur is not None else None, "main_available": main is not None}
    if cur is not None and main is not None:
        e["still_on_main"] = len(cur & main)
        e["fixed_on_main"] = sorted(cur - main)
    old_union = set()
    for t in olds:
        o = keys(load(R + "/" + pat.format(t)), kind)
        if o is not None:
            e["old" + t] = len(o)
            old_union |= o
    if cur is not None and main is not None:
        e["fixed_since_old"] = sorted(old_union - cur - main)
        hist_total += len(e["fixed_since_old"])
        onmain_total += len(e["fixed_on_main"])
    out[name] = e
v = out["vLLM"]
macros = {"TMainN": str(v.get("current")), "TMainStill": str(v.get("still_on_main")),
          "THistFixed": str(hist_total), "THistAbsentOnMain": str(onmain_total)}
json.dump({"macros": macros, "systems": out}, open(R + "/versions.json", "w"), indent=1)
print(json.dumps(macros))
for name, e in out.items():
    print(name, {k: (len(x) if isinstance(x, list) else x) for k, x in e.items()})
    for k in ("fixed_since_old", "fixed_on_main"):
        for x in e.get(k, []):
            print("   ", k, x)
