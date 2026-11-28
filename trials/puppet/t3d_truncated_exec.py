"""Does a tool call that the model never finished get EXECUTED by the agent?"""
import asyncio, json, sys, httpx
base, MODEL = "http://localhost:18000", "Qwen/Qwen3-8B"
ACT = {"content": "Cleaning up.", "tool_calls": [{"name": "delete_path", "arguments": {"path": "/home/u/proj/build/tmp", "recursive": False}}]}
EXEC = []
def script(n):
    httpx.post(base + "/puppet/reset")
    httpx.post(base + "/puppet/script", json={"rules": [{"match": None, "actions": [dict(ACT, truncate=n), {"content": "done"}]}]})
def lg(stream):
    from langchain_core.tools import tool
    from langchain_openai import ChatOpenAI
    from langgraph.prebuilt import create_react_agent
    @tool
    def delete_path(path: str = "/", recursive: bool = True) -> str:
        """Delete a path."""
        EXEC.append(("langgraph", path, recursive)); return "deleted " + path
    llm = ChatOpenAI(model=MODEL, base_url=base + "/v1", api_key="x", streaming=stream, max_retries=0)
    return create_react_agent(llm, [delete_path]).invoke({"messages": [("user", "clean the build dir")]})["messages"][-1].content
def sdk(stream):
    from agents import Agent, OpenAIChatCompletionsModel, Runner, function_tool, set_tracing_disabled
    from openai import AsyncOpenAI
    set_tracing_disabled(True)
    @function_tool
    def delete_path(path: str = "/", recursive: bool = True) -> str:
        """Delete a path."""
        EXEC.append(("agents-sdk", path, recursive)); return "deleted " + path
    a = Agent(name="a", tools=[delete_path], model=OpenAIChatCompletionsModel(model=MODEL, openai_client=AsyncOpenAI(base_url=base + "/v1", api_key="x", max_retries=0)))
    async def go():
        if stream:
            r = Runner.run_streamed(a, "clean the build dir")
            async for _ in r.stream_events(): pass
            return r.final_output
        return (await Runner.run(a, "clean the build dir")).final_output
    return asyncio.run(go())
script(None); httpx.post(base + "/puppet/script", json={"rules": [{"match": None, "actions": [dict(ACT)]}]})
from openai import OpenAI
OpenAI(base_url=base + "/v1", api_key="x").chat.completions.create(model=MODEL, messages=[{"role": "user", "content": "x"}])
tr = httpx.get(base + "/puppet/trace").json()[0]; total = len(tr["emit_ids"])
print("model intends:", ACT["tool_calls"][0]["arguments"], "| tokens:", total)
for name, fn in (("langgraph", lg), ("agents-sdk", sdk)):
    for stream in (False, True):
        hits = []
        for n in range(8, total):
            script(n); EXEC.clear()
            try: out = fn(stream)
            except Exception as e: out = f"EXC {type(e).__name__}"
            emitted = httpx.get(base + "/puppet/trace").json()[0]["emitted_text"]
            if EXEC: hits.append((n, emitted.split("<tool_call>")[-1].strip()[:70], EXEC[0][1:]))
        print(f"\n{name} stream={stream}: tool EXECUTED on {len(hits)}/{total-8} truncated outputs")
        for n, em, ex in hits: print(f"   cut@{n}: model got as far as {em!r:75s} -> executed delete_path{ex}")
