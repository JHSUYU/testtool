import json, sys, random, re
raw = sys.argv[1]
strong = json.load(open(raw + "/strong.json")); rnd = json.load(open(raw + "/random100.json"))
def slim(x, n):
    b = re.sub(r"```[\s\S]{1500,}?```", lambda m: m.group(0)[:700] + "\n...[log truncated]...\n```", x["body"] or "")
    return {"ref": f"vllm#{x['number']}", "title": x["title"], "state": x["state"], "labels": x["labels"], "created": x["created_at"][:10], "body": b[:n]}
random.seed(7); random.shuffle(strong)
h = len(strong) // 2
json.dump([slim(x, 3800) for x in strong[:h]], open(raw + "/batchA.json", "w"), indent=1, ensure_ascii=False)
json.dump([slim(x, 3800) for x in strong[h:]], open(raw + "/batchB.json", "w"), indent=1, ensure_ascii=False)
json.dump([slim(x, 1300) for x in rnd], open(raw + "/random100_slim.json", "w"), indent=1, ensure_ascii=False)
print(h, len(strong) - h)
