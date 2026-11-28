import json, sys, collections
A = json.load(open("codedA.json")) + json.load(open("codedB.json")); R = json.load(open("coded_random100.json"))
ins = [x for x in A if x["in_scope"]]
print("title-selected:", len(A), "in scope:", len(ins))
n = len(ins)
def share(name, f): print(f"  {name:34s} {sum(1 for x in ins if f(x)):3d}  {sum(1 for x in ins if f(x))/n:5.1%}")
share("interaction", lambda x: x["location"] == "interaction"); share("single-layer", lambda x: x["location"] == "single-layer")
share("multi-turn", lambda x: x["needs_multi_turn"] is True)
share("specific model behaviour", lambda x: x["needs_model_behaviour"] not in ("none", "unclear"))
share("fault", lambda x: x["needs_fault"] is True); share("stream-only", lambda x: x["needs_streaming"] == "stream-only")
share("nonstream-only", lambda x: x["needs_streaming"] == "nonstream-only")
share("second model", lambda x: x["needs_second_model"] is True)
share("silent", lambda x: str(x["impact"]).startswith("silent"))
share("at least one of 4", lambda x: x["needs_multi_turn"] is True or x["needs_model_behaviour"] not in ("none", "unclear") or x["needs_fault"] is True or x["needs_second_model"] is True)
print("behaviour:", collections.Counter(x["needs_model_behaviour"] for x in ins).most_common())
print("boundary:", collections.Counter(str(x["boundary"]) for x in ins).most_common())
print("impact:", collections.Counter(x["impact"] for x in ins).most_common())
comp = collections.Counter()
for x in ins:
    c = (x.get("component") or "unknown").lower()
    k = "tool parser" if "tool parser" in c or "tool_parser" in c else "reasoning parser" if "reasoning parser" in c else "reasoning x tool" if "reasoning" in c and "tool" in c \
        else "chat template" if "template" in c else "tool_choice path" if "tool_choice" in c else "responses API" if "responses" in c else "anthropic API" if "anthropic" in c \
        else "streaming" if "stream" in c else "request normalisation" if "normal" in c or "request" in c else "structured output" if "structured" in c else "other"
    comp[k] += 1
print("component class:", comp.most_common())
pc = collections.Counter((x.get("component") or "").lower() for x in ins if "parser" in (x.get("component") or "").lower())
print("distinct parser components named:", len(pc), "| top:", pc.most_common(12))
print("model families:", len({x.get("model_family") for x in ins if x.get("model_family")}), collections.Counter(x.get("model_family") for x in ins if x.get("model_family")).most_common(12))
print("clients named:", sum(1 for x in ins if x.get("client")), collections.Counter(x.get("client") for x in ins if x.get("client")).most_common(10))
print("random100 area:", collections.Counter(x["area"] for x in R).most_common(), "agentic:", sum(1 for x in R if x["agentic"]))
