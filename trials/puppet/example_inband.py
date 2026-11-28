"""Concrete example: a complete, valid tool call whose argument VALUE contains the
literal text "</tool_call>".  Shows, byte for byte:
  1. what the model emitted (ground truth, known to the puppet)
  2. what vLLM's frontend returned, non-streaming and streaming
  3. what LangGraph executed and what it wrote back into the next prompt
"""
import copy
import json

import httpx

import chains as CH

base = "http://localhost:18000"
CH.MODEL = MODEL = "Qwen/Qwen3-8B"
CITY = "A </tool_call> B"
CALL = {"content": "", "tool_calls": [{"name": "get_weather", "arguments": {"city": CITY}}]}
FINAL = {"content": "final " + CH.C("final")}
TOOLS = [{"type": "function", "function": CH.TOOL_SPEC}]
MSGS = [{"role": "system", "content": CH.SYSTEM}, {"role": "user", "content": "Q " + CH.C("user")}]


def script(actions):
    httpx.post(base + "/puppet/reset")
    httpx.post(base + "/puppet/script", json={"rules": [{"match": None, "actions": copy.deepcopy(actions)}], "default": FINAL})


def trace():
    return httpx.get(base + "/puppet/trace", timeout=60).json()


print("=" * 20, "1. model emission (ground truth at the token boundary)")
script([CALL])
r = httpx.post(base + "/v1/chat/completions", json={"model": MODEL, "messages": MSGS, "tools": TOOLS}, timeout=60).json()
t = trace()[0]
print(repr(t["emitted_text"]), " finish =", t["finish"])

print("=" * 20, "2a. vLLM non-streaming response")
m = r["choices"][0]
print(json.dumps({"finish_reason": m["finish_reason"], "content": m["message"].get("content"),
                  "tool_calls": m["message"].get("tool_calls")}, ensure_ascii=False, indent=1))

print("=" * 20, "2b. vLLM streaming response (deltas, merged)")
script([CALL])
content, calls, fin = "", {}, None
with httpx.stream("POST", base + "/v1/chat/completions",
                  json={"model": MODEL, "messages": MSGS, "tools": TOOLS, "stream": True}, timeout=60) as s:
    for line in s.iter_lines():
        if not line.startswith("data: ") or line == "data: [DONE]":
            continue
        ch = json.loads(line[6:])
        if not ch.get("choices"):
            continue
        d = ch["choices"][0]
        fin = d.get("finish_reason") or fin
        delta = d.get("delta", {})
        content += delta.get("content") or ""
        for tc in delta.get("tool_calls") or []:
            c = calls.setdefault(tc["index"], {"name": "", "arguments": ""})
            c["name"] += (tc.get("function") or {}).get("name") or ""
            c["arguments"] += (tc.get("function") or {}).get("arguments") or ""
print(json.dumps({"finish_reason": fin, "content": content, "tool_calls": calls}, ensure_ascii=False, indent=1))

print("=" * 20, "3. LangGraph (create_react_agent) on top, streaming and not")
from langchain_core.tools import tool  # noqa: E402
from langchain_openai import ChatOpenAI  # noqa: E402
from langgraph.prebuilt import create_react_agent  # noqa: E402

EXEC = []


@tool(description=CH.TOOL_SPEC["description"])
def get_weather(city: str, unit: str = "c") -> str:
    EXEC.append({"city": city, "unit": unit})
    return CH.run_tool("get_weather", {"city": city})


for stream in (False, True):
    script([CALL, FINAL])
    EXEC.clear()
    agent = create_react_agent(ChatOpenAI(model=MODEL, base_url=base + "/v1", api_key="x", streaming=stream, max_retries=0),
                               [get_weather], prompt=CH.SYSTEM)
    try:
        out = agent.invoke({"messages": [("user", "Q " + CH.C("user"))]}, {"recursion_limit": 20})["messages"][-1].content
    except Exception as e:  # noqa
        out = f"EXC {type(e).__name__}: {str(e)[:200]}"
    tr = trace()
    print(f"--- streaming={stream}")
    print("model asked for   :", json.dumps(CALL["tool_calls"][0]["arguments"]))
    print("tool executed with:", json.dumps(EXEC))
    print("returned to caller:", repr(out))
    print("model calls       :", len(tr))
    if len(tr) > 1:
        p = tr[1]["prompt_text"]
        i = p.find("<|im_start|>assistant")
        print("turn-2 prompt, from the assistant turn on:\n" + p[i:])
