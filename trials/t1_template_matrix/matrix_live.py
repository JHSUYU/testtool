"""T1b: the same history shapes, but sent as real requests to the real vLLM frontend
(puppet servers), observing the prompt at the model boundary."""
import copy, json, sys, httpx
sys.path.insert(0, "/users/ZhenyuLi/agent-serving-study/trials/t1_template_matrix")
import matrix as M
SERVERS = {"Qwen3-8B/hermes": ("http://localhost:18000", "Qwen/Qwen3-8B"),
           "Llama-3.3/llama3_json": ("http://localhost:18001", "unsloth/Llama-3.3-70B-Instruct"),
           "gemma-4/gemma4": ("http://localhost:18002", "unsloth/gemma-4-12b-it")}
def wire(msgs):
    out = copy.deepcopy(msgs)
    for m in out:
        for tc in m.get("tool_calls", []) or []:
            if not isinstance(tc["function"]["arguments"], str):
                tc["function"]["arguments"] = json.dumps(tc["function"]["arguments"])   # OpenAI wire format
        m.pop("name", None) if m["role"] == "tool" else None
    return out
res = {}
for sname, (base, model) in SERVERS.items():
    for shape, msgs in M.SHAPES.items():
        httpx.post(base + "/puppet/reset")
        r = httpx.post(base + "/v1/chat/completions", json={"model": model, "messages": wire(msgs), "tools": M.TOOLS}, timeout=60)
        tr = httpx.get(base + "/puppet/trace").json()
        if r.status_code != 200:
            res[(sname, shape)] = (f"REJECT {r.status_code}", r.json().get("error", {}).get("message", r.text)[:90].replace("\n", " "))
        else:
            miss = sorted(c[7:-4] for c in M.expected(msgs, True) if c not in tr[-1]["prompt_text"])
            res[(sname, shape)] = ("DROP", ",".join(miss)) if miss else ("OK", "")
print(f"{'shape':26s}" + "".join(f"{s:38s}" for s in SERVERS))
for shape in M.SHAPES:
    print(f"{shape:26s}" + "".join(f"{(res[(s, shape)][0] + ' ' + res[(s, shape)][1])[:36]:38s}" for s in SERVERS))
json.dump({f"{a}|{b}": v for (a, b), v in res.items()}, open("/users/ZhenyuLi/agent-serving-study/trials/t1_template_matrix/matrix_live.json", "w"), indent=1)
