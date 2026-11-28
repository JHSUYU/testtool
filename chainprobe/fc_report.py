"""Deduplicate constrained-path findings (fc.py) into candidates and relate them to the auto-path candidates.

Counting rule (same as fe_report.py, conservative):
  candidate = (component at fault, root-cause class); modes, chunkings, variants and required/named are merged.
  component = the model-specific tool parser for the structural-tag family; for the JSON family the code is shared
              by every backend, so a class counts ONCE however many backends show it.
  gate      = a (backend, tool_choice mode) whose plain call is not returned correctly both non-streaming and with
              one token per step is quarantined and contributes nothing.
A candidate already present in fe_bugs_conservative.json (same component, same class) is not new: it is the same
defect reached through another path.  It gains the evidence tier "grammar-admissible".

  python fc_report.py [-v]   reads /bulk/agent-serving/cp/fc/*.jsonl, writes fc_bugs.json
"""
import collections
import glob
import json
import os
import sys

import backends as B
from fe_report import MOD

V = "-v" in sys.argv
TAG = os.environ.get("TAG", "")
CLASS = {"format marker inside an argument": "tool delimiter inside an argument",
         "argument types": "argument type fidelity", "argument whitespace": "argument whitespace fidelity",
         "argument escaping": "argument escaping", "tool name characters": "tool name characters",
         "multiple calls": "multiple calls", "zero-argument call": "zero-argument call",
         "JSON layout": "argument layout (whitespace between JSON tokens)", "plain call": "single call (chunking)",
         "think marker inside an argument": "think delimiter after reasoning ended"}
JSON_SHARED = "shared:constrained JSON path (tool_choice with no response template)"


def main():
    cand = collections.defaultdict(lambda: {"backends": set(), "tc": set(), "modes": set(), "symptoms": set(), "example": None})
    quarantine, enforce, tg, fam, ntests, nrec = [], collections.defaultdict(set), collections.defaultdict(set), {}, 0, 0
    admissible = collections.Counter()
    special_seen = set()
    for fn in sorted(glob.glob(B.RUN + "/fc" + TAG + "/*.jsonl")):
        rows = [json.loads(l) for l in open(fn)]
        if not rows:
            continue
        h, b = rows[0], rows[0]["backend"]
        fam[b] = h["family"]
        tm = MOD.get(("tool", h["meta"]["tool_parser"]), h["meta"]["tool_parser"])
        rm = MOD.get(("reasoning", h["meta"]["reasoning_parser"]), h["meta"]["reasoning_parser"])
        nrec += len(rows) - 1
        G = collections.defaultdict(dict)          # (tc, step) -> mode -> record
        for r in rows[1:]:
            if r["kind"] == "E":
                enforce[f"tool:{tm}"].add(b)
            elif r["kind"] == "TG":
                tg[f"tool:{tm}"].add(b)
            elif r["kind"] == "G":
                # marker-in-data tests count only in the spelling with ordinary tokens
                if r["step"].startswith("D") and (r.get("tok") != "plain" or r.get("plain_ok") is False):
                    if r.get("tok") == "special" and r["symptoms"]:
                        special_seen.add((b, r["tc"], r["step"]))
                    continue
                G[(r["tc"], r["step"])][r["mode"]] = r
        ntests += len(G)
        for (tc, step), ms in G.items():
            admissible[next(iter(ms.values()))["cls"]] += 1
        for tc in ("required", "named"):
            comp = f"tool:{tm}" if h["family"].get(tc) == "structural_tag" else JSON_SHARED
            base = G.get((tc, "C"))
            if not base:
                continue
            if base["ns"]["symptoms"] or base["s1"]["symptoms"]:
                quarantine.append((b, tc, h["family"].get(tc), sorted(set(base["ns"]["symptoms"] + base["s1"]["symptoms"]))))
                continue
            chunk_broken = any(r["symptoms"] for r in base.values())
            for (t, step), ms in G.items():
                if t != tc:
                    continue
                bad = {m: r for m, r in ms.items() if r["symptoms"]}
                if not bad:
                    continue
                cls = CLASS[next(iter(ms.values()))["cls"]]
                stream_only = "ns" not in bad and "s1" not in bad
                if step in ("C", "C2") or (chunk_broken and stream_only):
                    cls = "single call (chunking)"
                c = cand[(f"reasoning:{rm} x tool:{tm}" if cls.startswith("think delimiter") else comp, cls)]
                c["backends"].add(b); c["tc"].add(tc); c["modes"] |= set(bad)
                for r in bad.values():
                    c["symptoms"] |= set(r["symptoms"])
                if c["example"] is None:
                    m, r = sorted(bad.items())[0]
                    c["example"] = {"backend": b, "tool_choice": tc, "step": step, "mode": m, "model_output": r["text"],
                                    "returned_calls": r["calls"], "returned_content": r["content"], "symptoms": r["symptoms"]}
            for r in rows[1:]:
                if r["kind"] == "GX" and r["tc"] == tc and "partial-call-returned-with-valid-json-args" in r["symptoms"]:
                    c = cand[(comp, "truncated call returned as a call")]
                    c["backends"].add(b); c["tc"].add(tc); c["modes"].add(r["mode"]); c["symptoms"] |= set(r["symptoms"])
                    if c["example"] is None:
                        c["example"] = {"backend": b, "tool_choice": tc, "step": r["step"], "mode": r["mode"], "cut": r["cut"],
                                        "of": r["of"], "emitted_tail": r["tail"], "returned_calls": r["calls"], "finish": r["finish"]}
    old = {(x["component"], x["root_cause"]) for x in json.load(open(B.RUN + f"/fe_bugs_conservative{TAG}.json"))}
    out = []
    for (comp, cls), c in sorted(cand.items()):
        out.append({"component": comp, "root_cause": cls, "path": "constrained (tool_choice)", "new": (comp, cls) not in old,
                    "backends": sorted(c["backends"]), "tool_choice": sorted(c["tc"]), "modes": sorted(c["modes"]),
                    "symptoms": sorted(c["symptoms"]), "example": c["example"]})
    if enforce:
        out.append({"component": "shared:tool_choice enforcement", "root_cause": "tool_choice=required/named silently not enforced",
                    "path": "constrained (tool_choice)", "new": True, "backends": sorted(set().union(*enforce.values())),
                    "parsers": sorted(enforce), "tool_choice": ["named", "required"], "modes": ["ns"],
                    "symptoms": ["tool_choice-not-enforced"],
                    "example": {"note": "no grammar is attached and no error is returned; a plain-text answer comes back as content"}})
    json.dump({"candidates": out, "inconsistent_template_vs_grammar": {k: sorted(v) for k, v in sorted(tg.items())},
               "quarantined": quarantine, "families": fam, "tests": ntests, "records": nrec,
               "admissible_tests_by_class": dict(admissible)},
              open(B.RUN + f"/fc_bugs{TAG}.json", "w"), indent=1, ensure_ascii=False)
    new = [o for o in out if o["new"]]
    print(f"backends {len(fam)}  families {dict(collections.Counter(f.get('required') for f in fam.values()))}")
    print(f"certified tests {ntests}, records {nrec}; quarantined (backend, mode) {len(quarantine)}")
    print(f"candidates on the constrained path: {len(out)}  = {len(out) - len(new)} already counted on the auto path "
          f"(now grammar-admissible) + {len(new)} new")
    print("by class:", collections.Counter(o["root_cause"] for o in out).most_common())
    print("new by class:", collections.Counter(o["root_cause"] for o in new).most_common())
    print("template printing not in grammar (not counted):", len(tg), sorted(tg))
    if V:
        for o in out:
            print(("NEW " if o["new"] else "old ") + f"{o['component']:55s} {o['root_cause']:42s} {','.join(o['backends'][:4])} {o['symptoms'][:3]}")
        for q in quarantine:
            print("quarantined", q)


if __name__ == "__main__":
    main()
