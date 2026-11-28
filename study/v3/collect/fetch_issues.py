"""Study v3 -- population collection (GitHub search API, unauthenticated, 10 requests/min).

For every repository in REPOS, fetch all issues created in the window whose text matches a fixed query.
No manual picking: the queries and the local regex filter below are the entire selection procedure.

  serving frontends : title must contain a chain keyword (query groups TITLE_Q)
  clients           : issue must mention an open serving stack (query groups STACK_Q); the chain-keyword
                      regex is applied locally afterwards (filter_issues.py)

Output: one JSON file per repository under OUT/<owner>__<repo>.json, resumable.
usage: python fetch_issues.py OUT [repo-substring ...]
"""
import json, os, sys, time, urllib.request, urllib.parse, datetime

WINDOW = ("2025-11-24", "2026-11-23")
SERVING = ["vllm-project/vllm", "sgl-project/sglang", "ggml-org/llama.cpp", "ollama/ollama", "ml-explore/mlx-lm"]
CLIENTS = ["BerriAI/litellm", "langchain-ai/langchain", "langchain-ai/langgraph", "openai/openai-agents-python",
           "pydantic/pydantic-ai", "run-llama/llama_index", "microsoft/autogen", "crewAIInc/crewAI",
           "openai/codex", "anomalyco/opencode", "cline/cline", "OpenHands/OpenHands"]
TITLE_Q = ["(tool OR tools OR function OR toolcall OR tool_call OR tool_calls) in:title",
           "(template OR jinja OR parser OR harmony OR tool_choice) in:title",
           "(reasoning OR thinking OR think OR reasoning_content OR finish_reason) in:title"]
STACK_Q = ['(vllm OR ollama OR sglang OR "llama.cpp" OR "llama-server")',
           '("lm studio" OR lmstudio OR "openai-compatible" OR "openai compatible" OR mlx)']
KEEP = ("number", "title", "body", "state", "state_reason", "created_at", "closed_at", "comments", "html_url")

def get(url):
    for i in range(10):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "research-script",
                                                       "Accept": "application/vnd.github+json"})
            return json.load(urllib.request.urlopen(req, timeout=60))
        except Exception as e:
            print("  retry", str(e)[:80], flush=True)
            time.sleep(40)
    raise SystemExit("gave up")

def search(q):
    """All results for q; splits the date window when the 1000-result cap is hit."""
    def run(a, b):
        items, page = [], 1
        while True:
            url = ("https://api.github.com/search/issues?q=" + urllib.parse.quote(f"{q} created:{a}..{b}")
                   + f"&per_page=100&page={page}&sort=created&order=asc")
            d = get(url); time.sleep(6.5)
            if "items" not in d:
                print("  bad response", str(d)[:200], flush=True); return items
            if page == 1 and d["total_count"] > 1000:
                da, db = datetime.date.fromisoformat(a), datetime.date.fromisoformat(b)
                mid = da + (db - da) // 2
                print(f"  split {a}..{b} total={d['total_count']}", flush=True)
                return run(a, mid.isoformat()) + run((mid + datetime.timedelta(days=1)).isoformat(), b)
            items += d["items"]
            if len(d["items"]) < 100: return items
            page += 1
    return run(*WINDOW)

def main():
    out = sys.argv[1]; only = sys.argv[2:]
    os.makedirs(out, exist_ok=True)
    for kind, repos, queries in (("serving", SERVING, TITLE_Q), ("client", CLIENTS, STACK_Q)):
        for repo in repos:
            if only and not any(o in repo for o in only): continue
            path = os.path.join(out, repo.replace("/", "__") + ".json")
            if os.path.exists(path): print("have", repo, flush=True); continue
            seen = {}
            for qi, q in enumerate(queries):
                for it in search(f"repo:{repo} is:issue {q}"):
                    if "pull_request" in it: continue
                    r = {k: it.get(k) for k in KEEP}
                    r["labels"] = [l["name"] for l in it["labels"]]
                    r["matched_query"] = sorted(set(seen.get(it["number"], {}).get("matched_query", []) + [qi]))
                    seen[it["number"]] = r
                print(f"{repo} q{qi}: cumulative {len(seen)}", flush=True)
            json.dump({"repo": repo, "kind": kind, "window": WINDOW, "queries": queries,
                       "fetched_at": datetime.datetime.utcnow().isoformat() + "Z",
                       "issues": sorted(seen.values(), key=lambda r: r["number"])}, open(path, "w"))
            print("wrote", path, len(seen), flush=True)

if __name__ == "__main__":
    main()
