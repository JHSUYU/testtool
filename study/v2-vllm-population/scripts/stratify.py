"""Keyword stratification of the vLLM bug population (data only; nothing in the issue text is executed)."""
import json, re, sys, random, collections
d = json.load(open(sys.argv[1]))
print("population:", len(d), "state:", collections.Counter(x["state"] for x in d))
K = {
 "tool-calling": r"tool[ _-]?call|tool[ _-]?pars|function[ _-]?call|tool_choice|tool-choice|\btools\b.*(chat|completion)|auto-tool",
 "chat-template": r"chat[ _-]?template|jinja|apply_chat_template|generation prompt",
 "reasoning": r"reasoning[ _-]?(content|parser|effort)?|<think>|thinking|enable_thinking",
 "streaming": r"stream(ing)?\b.*(chat|completion|delta|chunk|sse)|\bdelta\b|finish_reason|\bsse\b",
 "api-surface": r"/v1/(chat/completions|responses|messages)|responses api|anthropic|chat completion|openai[- ]compatible|harmony",
 "structured-output": r"structured output|guided[ _](json|decoding|grammar)|response_format|json[ _]schema|xgrammar|outlines",
}
def tags(x):
    t = (x["title"] + "\n" + (x["body"] or "")).lower()
    return [k for k, p in K.items() if re.search(p, t)]
def title_tags(x):
    t = x["title"].lower()
    return [k for k, p in K.items() if re.search(p, t)]
for x in d:
    x["tags"], x["ttags"] = tags(x), title_tags(x)
chain = [x for x in d if set(x["tags"]) & {"tool-calling", "chat-template", "reasoning"}]
strong = [x for x in d if set(x["ttags"]) & {"tool-calling", "chat-template", "reasoning"}]
print("body-or-title mentions tool/template/reasoning:", len(chain), f"{len(chain)/len(d):.1%}")
print("title mentions tool/template/reasoning:", len(strong), f"{len(strong)/len(d):.1%}")
print("per tag (any):", {k: sum(k in x["tags"] for x in d) for k in K})
print("per tag (title):", {k: sum(k in x["ttags"] for x in d) for k in K})
print("labels:", collections.Counter(l for x in d for l in x["labels"]).most_common(25))
by_month = collections.Counter(x["created_at"][:7] for x in d); sm = collections.Counter(x["created_at"][:7] for x in strong)
print("by month:", {m: (by_month[m], sm[m]) for m in sorted(by_month)})
random.seed(20261123)
json.dump(strong, open(sys.argv[2], "w"))
# random 100 from the *whole* population, for an unbiased relevance estimate by a human/agent reader
json.dump(random.sample(d, 100), open(sys.argv[3], "w"))
print("body length median (strong):", sorted(len(x["body"] or "") for x in strong)[len(strong)//2])
