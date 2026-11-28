"""Which oracle / relation is needed to detect each candidate?  (vLLM auto path, from stored fe.py records)

For every conservative candidate (component x root-cause class) take its supporting cells and ask whether a weaker
tester would have seen it:
  crash        only errors visible to the client (HTTP != 200, stream error event)
  differential stream vs non-stream output differ (no ground truth)
  T/ns         ground truth, non-streaming only
  T/s1         ground truth, + streaming with one token per engine step
  K            + other token batchings
  X            + truncation sweep
  O            + template knobs
  python ablate.py  -> /bulk/agent-serving/cp/ablation.json
"""
import collections, json, os
import backends as B
from fe_report import load, STREAM

RC = None
def main():
    cells, meta = load()
    raw = json.load(open(B.RUN + "/fe_bugs.json"))
    cons = json.load(open(B.RUN + "/fe_bugs_conservative.json"))
    cons = [c for c in cons if not c["root_cause"].startswith("AMBIGUOUS")]
    by = collections.defaultdict(list)
    for r in raw:
        by[r["component"]].append(r)
    res, order = [], ["crash", "differential", "T/ns", "T/s1", "K", "X", "O"]
    for c in cons:
        flags = set()
        for r in by[c["component"]]:
            if r["family"] not in c["families"]:
                continue
            for b in r["backends"]:
                for st in r["steps"]:
                    step, knob = (st.split("[")[0], st.split("[")[1][:-1]) if "[" in st else (st, "")
                    kind = "X" if r["family"].startswith("truncated-") and r["family"] != "truncated-inside-reasoning" else \
                        ("SC" if (knob in ("plain", "nullable", "anyOf", "allOf", "ref")) else ("O" if knob else "T"))
                    modes = cells.get((b, kind, step, knob), {})
                    recs = []
                    for m, x in modes.items():
                        for rr in (x if isinstance(x, list) else [x]):
                            sy = [s for s in rr["symptoms"] if not s.startswith("info:")]
                            if sy:
                                recs.append((m, sy, rr))
                    for m, sy, rr in recs:
                        if any(s.startswith("http-") or s == "stream-error-event" for s in sy):
                            flags.add("crash")
                        flags.add({"T": "T/ns" if m == "ns" else ("T/s1" if m == "s1" else "K"), "X": "X", "O": "O", "SC": "S"}[kind])
                    if kind == "T" and "ns" in modes and "s1" in modes and not isinstance(modes["ns"], list):
                        a, s1 = modes["ns"], modes["s1"]
                        if (a.get("calls"), a.get("content")) != (s1.get("calls"), s1.get("content")) and recs:
                            flags.add("differential")
        if c["component"].startswith("shared:schema"):
            flags.add("S")
            if "http-" in c["component"]:
                flags.add("crash")
        res.append({"component": c["component"], "root_cause": c["root_cause"], "flags": sorted(flags)})
    n = len(res)
    out = {"n": n, "crash_oracle": sum("crash" in r["flags"] for r in res),
           "differential_only": sum("differential" in r["flags"] for r in res),
           "cumulative": {}, "needs": collections.Counter()}
    for r in res:
        first = next((o for o in ["T/ns", "T/s1", "K", "X", "S", "O"] if o in r["flags"]), "none")
        out["needs"][first] += 1
    cum = 0
    for o in ["T/ns", "T/s1", "K", "X", "S", "O", "none"]:
        cum += out["needs"].get(o, 0); out["cumulative"][o] = cum
    out["needs"] = dict(out["needs"])
    out["silent"] = n - out["crash_oracle"]
    out["by_class_crash"] = {k: [sum(1 for r in res if r["root_cause"] == k and "crash" in r["flags"]), sum(1 for r in res if r["root_cause"] == k)]
                             for k in sorted({r["root_cause"] for r in res})}
    json.dump({"summary": out, "candidates": res}, open(B.RUN + "/ablation.json", "w"), indent=1)
    print(json.dumps(out, indent=1))

if __name__ == "__main__":
    main()
