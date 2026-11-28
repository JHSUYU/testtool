"""Study v3 -- draw the stratified random sample and write coder batches.

  issues, serving repos : SERVING_FRAC of the kept issues of each repo (all, if the repo has < 60)
  issues, client repos  : CLIENT_N in total, proportional to kept issues, at least MIN_CLIENT per repo
  fix commits           : COMMIT_N in total, proportional per system, at least MIN_COMMIT per system
  second coder          : DOUBLE_ISSUES / DOUBLE_COMMITS drawn from the samples above (blind re-coding)

usage: python make_batches.py RAW_DIR SAMPLE_DIR
"""
import glob, json, os, random, re, sys, collections
SEED, SERVING_FRAC, CLIENT_N, MIN_CLIENT = 20261125, 0.55, 330, 8
COMMIT_N, MIN_COMMIT, DOUBLE_ISSUES, DOUBLE_COMMITS, BATCH = 300, 20, 160, 80, 80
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

frame = json.load(open(raw + "/frame.json"))
issues = {}
for f in glob.glob(raw + "/issues/*.json"):
    d = json.load(open(f))
    for i in d["issues"]:
        issues[(d["repo"], i["number"])] = i
kept = collections.defaultdict(list)
for r in frame:
    if not r["excluded"]:
        kept[(r["kind"], r["repo"])].append(r["number"])
sample, plan = [], {}
ctot = sum(len(v) for (k, _), v in kept.items() if k == "client")
for (kind, repo), nums in sorted(kept.items()):
    nums = sorted(nums)
    if kind == "serving":
        n = len(nums) if len(nums) < 60 else round(SERVING_FRAC * len(nums))
    else:
        n = min(len(nums), max(MIN_CLIENT, round(CLIENT_N * len(nums) / ctot)))
    pick = sorted(rnd.sample(nums, n))
    plan[repo] = {"kind": kind, "kept": len(nums), "sampled": n}
    sample += [(kind, repo, x) for x in pick]
rnd.shuffle(sample)                       # every batch mixes repositories
def row(kind, repo, num):
    i = issues[(repo, num)]
    return {"id": f"{repo}#{num}", "repo_kind": kind, "title": i["title"], "labels": i["labels"], "state": i["state"],
            "state_reason": i["state_reason"], "created": i["created_at"][:10], "comments": i["comments"],
            "body": clean(i["body"])}
rows = [row(*s) for s in sample]
nb = 0
for k in range(0, len(rows), BATCH):
    json.dump(rows[k:k + BATCH], open(f"{out}/issues_{nb:02d}.json", "w"), indent=1, ensure_ascii=False); nb += 1
dbl = rnd.sample(rows, DOUBLE_ISSUES)
for k in range(0, len(dbl), BATCH):
    json.dump(dbl[k:k + BATCH], open(f"{out}/issues2_{k // BATCH:02d}.json", "w"), indent=1, ensure_ascii=False)

commits = json.load(open(raw + "/commits/fix_commits.json"))["commits"]
bysys = collections.defaultdict(list)
for c in commits: bysys[c["sys"]].append(c)
csample, cplan = [], {}
for s, cs in sorted(bysys.items()):
    n = min(len(cs), max(MIN_COMMIT, round(COMMIT_N * len(cs) / len(commits))))
    cplan[s] = {"fix_titled": len(cs), "sampled": n}
    csample += rnd.sample(sorted(cs, key=lambda c: c["sha"]), n)
rnd.shuffle(csample)
def crow(c):
    return {"id": f"{c['sys']}@{c['sha'][:10]}", "date": c["date"][:10], "title": c["title"], "body": clean(c["body"], 1400),
            "source_files": [f"{f['path']} (+{f['add']}/-{f['del']})" for f in c["src_files"]][:12],
            "files_in_commit": len(c["all_files"]), "touches_test": c["touches_test"]}
crows = [crow(c) for c in csample]
nc = 0
for k in range(0, len(crows), BATCH):
    json.dump(crows[k:k + BATCH], open(f"{out}/commits_{nc:02d}.json", "w"), indent=1, ensure_ascii=False); nc += 1
cdbl = rnd.sample(crows, DOUBLE_COMMITS)
json.dump(cdbl, open(f"{out}/commits2_00.json", "w"), indent=1, ensure_ascii=False)
json.dump({"seed": SEED, "issues": plan, "issue_sample": len(rows), "issue_batches": nb, "double_issues": len(dbl),
           "commits": cplan, "commit_sample": len(crows), "commit_batches": nc, "double_commits": len(cdbl)},
          open(f"{out}/PLAN.json", "w"), indent=1)
print(json.dumps(json.load(open(f"{out}/PLAN.json")), indent=1))
