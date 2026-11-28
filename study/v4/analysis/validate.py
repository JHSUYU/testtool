"""Check a coded batch against codebook-v4.  usage: validate.py SAMPLE.json CODED.json"""
import json, sys
V = {
 "scope": ["in", "out-single", "out-feature", "out-other", "unclear"],
 "situation": ["subagent", "handoff", "compaction", "resume", "model-switch", "retry", "parallel", "long-context", "replay", "other", "unclear"],
 "state_item": ["reasoning", "tool-pairing", "tool-arguments", "tool-result", "instructions", "roles-order", "identity", "whole-history",
                "accounting", "control", "provider-fields", "other", "unclear"],
 "hop": ["store", "orchestrate", "serialize", "translate", "server-accept", "server-render", "model", "unclear"],
 "effect": ["wedge", "reject-once", "silent-corruption", "wrong-action", "lost-work", "loop", "cost", "crash", "other", "unclear"],
 "loud": ["silent", "loud"],
 "onset": ["second-turn", "after-event", "after-many", "first", "unclear"],
 "provider_dependent": ["yes", "no", "unclear"],
 "scripted": ["yes", "no", "unclear"],
 "invariant": ["accept", "log", "render", "append-only", "exactly-once", "delegation", "termination", "isolation", "none-of-these", "unclear"],
}
sample = json.load(open(sys.argv[1])); coded = json.load(open(sys.argv[2]))
ids = [r["id"] for r in sample]; got = {r.get("id"): r for r in coded}
errs = []
for i in ids:
    r = got.get(i)
    if r is None: errs.append(f"missing {i}"); continue
    if r.get("scope") not in V["scope"]: errs.append(f"{i}: scope={r.get('scope')!r}"); continue
    if r["scope"] != "in": continue
    for k, vs in V.items():
        if r.get(k) not in vs: errs.append(f"{i}: {k}={r.get(k)!r}")
extra = set(got) - set(ids)
if extra: errs.append(f"unknown ids: {sorted(extra)[:5]}")
print("\n".join(errs[:60]) if errs else f"OK {len(ids)} records")
sys.exit(1 if errs else 0)
