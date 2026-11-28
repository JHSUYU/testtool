"""Study v4 -- mechanical filter, stratified random sample, coder batches.

Frame: issues fetched by fetch_issues.py (title keyword of a conversation-level situation), minus feature requests,
questions, docs and duplicates (labels / title prefix).  Sample: per (repository, situation) stratum, proportional
with a floor, capped per repository so that the two largest trackers do not dominate.
usage: python make_batches.py RAW_V4_DIR SAMPLE_DIR
"""
import collections, glob, json, os, random, re, sys
SEED, TOTAL, FLOOR, CAP_REPO, BATCH, DOUBLE = 20261126, 640, 6, 150, 80, 160
NOT_BUG_TITLE = re.compile(r"^\s*\[?(feature|feat|rfc|usage|doc|docs|question|enhancement|proposal|discussion|roadmap|tracking|idea)\b|"
                           r"feature request|^\s*(add|support|allow|enable|implement|provide|expose|make it possible)\b|\bsupport for\b|^\s*(how|why|is there|can i|could)\b", re.I)
NOT_BUG_LABEL = {"feature request", "enhancement", "documentation", "question", "rfc", "feature", "proposal", "discussion", "type: feature",
                 "kind/feature", "type:feature", "feature-request", "docs", "idea"}
raw, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
rnd = random.Random(SEED)

def clean(body, limit=2400):
    b = body or ""
    b = re.sub(r"<details>.*?</details>", "[details omitted]", b, flags=re.S | re.I)
    b = re.sub(r"<!--.*?-->", "", b, flags=re.S)
    def fence(m):
        lines = m.group(0).splitlines()
        return "\n".join(lines[:14] + ["... [%d more lines]" % (len(lines) - 14), "```"]) if len(lines) > 16 else m.group(0)
    b = re.sub(r"```.*?```", fence, b, flags=re.S)
    b = re.sub(r"\n{3,}", "\n\n", b).strip()
    return b[:limit] + (" ...[truncated]" if len(b) > limit else "")

strata, funnel = collections.defaultdict(list), collections.Counter()
for f in sorted(glob.glob(raw + "/*.json")):
    d = json.load(open(f))
    for i in d["issues"]:
        funnel[(d["repo"], "fetched")] += 1
        labels = {l.lower() for l in i["labels"]}
        if labels & NOT_BUG_LABEL or NOT_BUG_TITLE.search(i["title"] or "") or i.get("state_reason") == "duplicate":
            continue
        funnel[(d["repo"], "kept")] += 1
        strata[(d["repo"], i["situations"][0])].append(i)
kept = sum(len(v) for v in strata.values())
by_repo = collections.Counter()
plan, sample = {}, []
for (repo, sit), items in sorted(strata.items(), key=lambda kv: len(kv[1])):
    n = min(len(items), max(FLOOR, round(TOTAL * len(items) / kept)))
    n = max(0, min(n, CAP_REPO - by_repo[repo]))
    by_repo[repo] += n
    plan[f"{repo}|{sit}"] = {"kept": len(items), "sampled": n}
    for i in rnd.sample(sorted(items, key=lambda x: x["number"]), n):
        sample.append({"id": f"{repo}#{i['number']}", "query_situation": sit, "title": i["title"], "labels": i["labels"], "state": i["state"],
                       "state_reason": i["state_reason"], "created": i["created_at"][:10], "comments": i["comments"], "body": clean(i["body"])})
rnd.shuffle(sample)
nb = 0
for k in range(0, len(sample), BATCH):
    json.dump(sample[k:k + BATCH], open(f"{out}/issues_{nb:02d}.json", "w"), indent=1, ensure_ascii=False); nb += 1
dbl = rnd.sample(sample, min(DOUBLE, len(sample)))
for k in range(0, len(dbl), BATCH):
    json.dump(dbl[k:k + BATCH], open(f"{out}/issues2_{k // BATCH:02d}.json", "w"), indent=1, ensure_ascii=False)
json.dump({"seed": SEED, "fetched": sum(v for (r, s), v in funnel.items() if s == "fetched"), "kept": kept, "sampled": len(sample), "batches": nb,
           "double": len(dbl), "by_repo": {r: {"fetched": funnel[(r, "fetched")], "kept": funnel[(r, "kept")], "sampled": by_repo[r]} for r in sorted(by_repo)},
           "strata": plan}, open(f"{out}/PLAN.json", "w"), indent=1)
p = json.load(open(f"{out}/PLAN.json")); print({k: p[k] for k in ("fetched", "kept", "sampled", "batches", "double")}); print(p["by_repo"])
