"""Fetch every vLLM issue labelled `bug` created in a window (GitHub search API, unauthenticated)."""
import json, sys, time, urllib.request, urllib.parse
OUT = sys.argv[1]
WIN = [("2026-05-01","2026-05-31"),("2026-06-01","2026-06-30"),("2026-07-01","2026-07-31"),("2026-08-01","2026-08-31"),
       ("2026-09-01","2026-09-30"),("2026-10-01","2026-10-31"),("2026-11-01","2026-11-23")]
def get(url):
    for _ in range(8):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "research-script", "Accept": "application/vnd.github+json"})
            return json.load(urllib.request.urlopen(req, timeout=60))
        except Exception as e:
            print("retry", e, flush=True); time.sleep(30)
    raise SystemExit("gave up")
seen, out = set(), []
for a, b in WIN:
    page = 1
    while True:
        q = urllib.parse.quote(f"repo:vllm-project/vllm is:issue label:bug created:{a}..{b}")
        d = get(f"https://api.github.com/search/issues?q={q}&per_page=100&page={page}&sort=created&order=asc")
        for it in d["items"]:
            if it["number"] in seen: continue
            seen.add(it["number"])
            out.append({k: it.get(k) for k in ("number","title","body","state","state_reason","created_at","closed_at","comments")} | {"labels": [l["name"] for l in it["labels"]]})
        print(a, page, len(d["items"]), d["total_count"], len(out), flush=True)
        if len(d["items"]) < 100: break
        page += 1; time.sleep(7)
    time.sleep(7)
json.dump(out, open(OUT, "w"))
