import json, urllib.request, sys
def get(u):
    return json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent":"curl/8"}), timeout=30))
seen = {}
for sort in ("downloads", "likes7d", "trendingScore"):
    for task in ("text-generation", "image-text-to-text"):
        try:
            ms = get(f"https://huggingface.co/api/models?pipeline_tag={task}&sort={sort}&direction=-1&limit=120")
        except Exception as e:
            print("ERR", sort, task, e, file=sys.stderr); continue
        for m in ms:
            seen.setdefault(m["id"], {"downloads": m.get("downloads"), "gated": m.get("gated"), "tags": m.get("tags", [])[:0]})
json.dump(seen, open("/bulk/agent-serving/templates/_candidates.json", "w"), indent=1)
print(len(seen))
for k, v in list(seen.items())[:400]:
    print(k, v["downloads"], v["gated"])
