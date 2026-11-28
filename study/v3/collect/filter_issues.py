"""Study v3 -- mechanical filter and sampling frame.

  serving repos : every title-matched issue that is not marked as a feature request / question / docs
  client repos  : issues that mention an open serving stack (the fetch query) AND whose title or body contains
                  a chain keyword (CHAIN), same exclusion of feature requests

Writes frame.json: one row per issue with repo, number, kind, and the reason when excluded.
usage: python filter_issues.py RAW_DIR OUT_FRAME
"""
import glob, json, re, sys, collections
CHAIN = re.compile(r"tool[ _\-]?calls?|function[ _\-]?call|tool_choice|tool[ _]use|chat[ _\-]?template|jinja|"
                   r"reasoning|thinking|<think>|finish_reason|structured[ _\-]?output|response_format|tool[ _]pars", re.I)
NOT_BUG_TITLE = re.compile(r"^\s*\[?(feature|feat|rfc|usage|doc|docs|performance|installation|question|new model|"
                           r"enhancement|proposal|discussion|roadmap|tracking)\b|feature request|\bsupport for\b|"
                           r"^\s*(add|support|allow|enable|implement)\b", re.I)
NOT_BUG_LABEL = {"feature request", "enhancement", "documentation", "question", "rfc", "usage", "new-model",
                 "feature", "proposal", "discussion", "performance", "installation", "help wanted", "new model",
                 "type: feature", "kind/feature", "type:feature"}
rows = []
for f in sorted(glob.glob(sys.argv[1] + "/*.json")):
    d = json.load(open(f))
    for i in d["issues"]:
        why = None
        labels = {l.lower() for l in i["labels"]}
        text = (i["title"] or "") + "\n" + (i["body"] or "")
        if labels & NOT_BUG_LABEL: why = "label:not-bug"
        elif NOT_BUG_TITLE.search(i["title"] or ""): why = "title:not-bug"
        elif d["kind"] == "client" and not CHAIN.search(text): why = "no-chain-keyword"
        elif i.get("state_reason") == "duplicate": why = "duplicate"
        rows.append({"repo": d["repo"], "kind": d["kind"], "number": i["number"], "state": i["state"],
                     "state_reason": i["state_reason"], "created_at": i["created_at"], "excluded": why})
json.dump(rows, open(sys.argv[2], "w"))
c = collections.Counter((r["repo"], r["excluded"] or "KEPT") for r in rows)
for repo in sorted({r["repo"] for r in rows}):
    tot = sum(v for (rp, _), v in c.items() if rp == repo)
    print(f"{repo:32s} fetched {tot:5d}  kept {c[(repo,'KEPT')]:5d}   " +
          " ".join(f"{k}={v}" for (rp, k), v in sorted(c.items()) if rp == repo and k != "KEPT"))
print("TOTAL fetched", len(rows), "kept", sum(1 for r in rows if not r["excluded"]))
