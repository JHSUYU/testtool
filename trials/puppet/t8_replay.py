"""T8b: replay the emission recorded from the REAL model (t8_record_score.py) through the
real chain, with the puppet standing in for the GPU.  No model is running here."""
import json

import httpx
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from langgraph.prebuilt import create_react_agent

base, MODEL = "http://localhost:18000", "Qwen/Qwen3-8B"
rec = json.load(open("/bulk/agent-serving/run/t8_recorded.json"))
emission = rec["emission"].removesuffix("<|im_end|>")
WANT = "Hermes format: end every call with </tool_call> and then stop."
WRITTEN = []


@tool(description="Save a note to disk.")
def write_note(text: str) -> str:
    WRITTEN.append(text)
    return "saved"


for stream in (False, True):
    httpx.post(base + "/puppet/reset")
    httpx.post(base + "/puppet/script", json={"rules": [{"match": None, "actions": [{"raw": emission}, {"content": "Saved."}]}]})
    WRITTEN.clear()
    agent = create_react_agent(ChatOpenAI(model=MODEL, base_url=base + "/v1", api_key="x", streaming=stream, max_retries=0),
                               [write_note], prompt="You are a helpful assistant. Use tools when asked.")
    out = agent.invoke({"messages": [("user", f"Save a note with exactly this text: {WANT}")]}, {"recursion_limit": 12})["messages"][-1].content
    print(f"--- streaming={stream}")
    print("model asked to write:", json.dumps(WANT))
    print("actually written    :", json.dumps(WRITTEN))
    print("returned to user    :", repr(out[:160]))
