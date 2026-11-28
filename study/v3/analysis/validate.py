"""Check a coded batch against codebook-v3 (vocabulary, completeness).  usage: validate.py SAMPLE.json CODED.json"""
import json, sys
V = {
 "scope": ["in", "out-feature", "out-engine", "out-notbug", "out-other", "unclear"],
 "component": ["chat-template", "request-normalisation", "tool-parser", "reasoning-parser", "constrained-path",
               "stream-assembly", "detokenisation", "protocol-adapter", "client", "model", "unclear"],
 "symptom": ["call-lost", "call-wrong", "content-wrong", "reasoning-wrong", "prompt-wrong", "metadata-wrong",
             "reject", "crash", "hang", "other"],
 "loud": ["silent", "loud"],
 "trigger_output": ["none", "plain-call", "multi-call", "text+call", "reasoning", "delimiter-in-data", "arg-shape",
                    "format-variant", "truncated-or-empty", "plain-text", "unclear"],
 "trigger_request": ["plain", "constraint", "thinking-flag", "tool-schema", "history", "content-shape", "other-flag",
                     "unclear"],
 "delivery": ["stream-only", "nonstream-only", "both", "unclear"],
 "chunk_dependent": [True, False],
 "root_pattern": ["end-of-stream", "in-band", "incremental-state", "path-divergence", "composition",
                  "lossy-conversion", "format-drift", "template-logic", "validation", "client-assumption", "other",
                  "unclear"],
 "scripted": ["yes", "no", "unclear"],
 "needs_history": [True, False],
 "sibling": [True, False],
}
BLAME = ["serving", "client", "contract", "model", "unclear", None]
LOCALITY = ["one-parser", "shared", "several-parsers", "client", "unclear"]
sample = json.load(open(sys.argv[1])); coded = json.load(open(sys.argv[2]))
ids = [r["id"] for r in sample]; got = {r.get("id"): r for r in coded}
errs = []
commit = "@" in ids[0]
for i in ids:
    r = got.get(i)
    if r is None: errs.append(f"missing {i}"); continue
    if commit:
        if r.get("kind") not in ("fix", "not-fix"): errs.append(f"{i}: kind={r.get('kind')!r}"); continue
        if r["kind"] == "not-fix": continue
        if r.get("locality") not in LOCALITY: errs.append(f"{i}: locality={r.get('locality')!r}")
        if r.get("scope") is None: r["scope"] = "in"
    if r.get("scope") not in V["scope"]: errs.append(f"{i}: scope={r.get('scope')!r}"); continue
    if r["scope"] != "in": continue
    for k, vs in V.items():
        if r.get(k) not in vs: errs.append(f"{i}: {k}={r.get(k)!r}")
    if not commit and r.get("blame") not in BLAME: errs.append(f"{i}: blame={r.get('blame')!r}")
    for k in ("family", "parser"):
        if not isinstance(r.get(k), str): errs.append(f"{i}: {k} must be a string ('none' if absent)")
extra = set(got) - set(ids)
if extra: errs.append(f"unknown ids: {sorted(extra)[:5]}")
print("\n".join(errs[:60]) if errs else f"OK {len(ids)} records")
sys.exit(1 if errs else 0)
