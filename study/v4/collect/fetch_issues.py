"""Study v4 -- conversation-level defects: long-horizon, multi-round, parent/child, cross-chain.

Population: issues of the last twelve months in agent frameworks, coding agents and one gateway whose TITLE contains a
keyword of one of four situations.  No restriction to a serving stack.  Queries and the filter in make_batches.py are
the entire selection procedure.
usage: python fetch_issues.py OUT_DIR [repo-substring ...]
"""
import datetime, json, os, sys, time, urllib.parse, urllib.request

WINDOW = ("2025-11-24", "2026-11-23")
REPOS = ["langchain-ai/langgraph", "langchain-ai/langchain", "openai/openai-agents-python", "microsoft/autogen", "crewAIInc/crewAI",
         "pydantic/pydantic-ai", "run-llama/llama_index", "openai/codex", "anomalyco/opencode", "cline/cline", "OpenHands/OpenHands",
         "BerriAI/litellm"]
QUERIES = {
    "delegation": '(subagent OR "sub-agent" OR handoff OR delegation OR supervisor OR "multi-agent") in:title',
    "compaction": '(compaction OR compact OR summarization OR "context window" OR truncation OR trim) in:title',
    "resume": '(resume OR checkpoint OR session OR restore OR fork OR rewind) in:title',
    "history": '(history OR "tool_call_id" OR "tool_use_id" OR "tool result" OR "previous_response_id" OR "tool_use") in:title',
    "switch": '(fallback OR "switch model" OR "model switch" OR retry OR interrupted OR "mid-stream") in:title',
}
KEEP = ("number", "title", "body", "state", "state_reason", "created_at", "closed_at", "comments", "html_url")

def get(url):
    for _ in range(10):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "research-script", "Accept": "application/vnd.github+json"})
            return json.load(urllib.request.urlopen(req, timeout=60))
        except Exception as e:
            code = getattr(e, "code", None)
            if code == 422:
                return {"items": [], "total_count": 0, "skipped": True}
            print("  retry", str(e)[:80], flush=True); time.sleep(40)
    return {"items": [], "total_count": 0, "skipped": True}

def search(q):
    def run(a, b):
        items, page = [], 1
        while True:
            url = ("https://api.github.com/search/issues?q=" + urllib.parse.quote(f"{q} created:{a}..{b}") + f"&per_page=100&page={page}&sort=created&order=asc")
            d = get(url); time.sleep(6.5)
            if page == 1 and d.get("total_count", 0) > 1000:
                da, db = datetime.date.fromisoformat(a), datetime.date.fromisoformat(b)
                mid = da + (db - da) // 2
                return run(a, mid.isoformat()) + run((mid + datetime.timedelta(days=1)).isoformat(), b)
            items += d.get("items", [])
            if len(d.get("items", [])) < 100: return items
            page += 1
    return run(*WINDOW)

out = sys.argv[1]; only = sys.argv[2:]
os.makedirs(out, exist_ok=True)
for repo in REPOS:
    if only and not any(o in repo for o in only): continue
    path = os.path.join(out, repo.replace("/", "__") + ".json")
    if os.path.exists(path): print("have", repo, flush=True); continue
    seen = {}
    for name, q in QUERIES.items():
        for it in search(f"repo:{repo} is:issue {q}"):
            if "pull_request" in it: continue
            r = seen.get(it["number"]) or {k: it.get(k) for k in KEEP}
            r["labels"] = [l["name"] for l in it["labels"]]
            r["situations"] = sorted(set(r.get("situations", []) + [name]))
            seen[it["number"]] = r
        print(f"{repo} {name}: cumulative {len(seen)}", flush=True)
    json.dump({"repo": repo, "window": WINDOW, "queries": QUERIES, "fetched_at": datetime.datetime.utcnow().isoformat() + "Z",
               "issues": sorted(seen.values(), key=lambda r: r["number"])}, open(path, "w"))
    print("wrote", path, len(seen), flush=True)
print("FETCHDONE")
