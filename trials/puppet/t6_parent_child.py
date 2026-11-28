"""T6: parent agent delegates to a child agent (sub-agent-as-tool).  The CHILD's model
misbehaves once.  What does the PARENT's model get to see?

At the serving boundary a fault has an out-of-band signal (finish_reason, HTTP status).
The child->parent return value is a plain string.  We look at the parent's next prompt
(ground truth: the tokens the parent's model receives) and ask whether any trace of the
child's fault survived the agent boundary.

One puppet server plays both models; rules are matched on the system-prompt canary.
"""
import asyncio
import copy
import json
import re
import sys

import httpx

import chains as CH

base = "http://localhost:18000"
CH.MODEL = MODEL = "Qwen/Qwen3-8B"
C = CH.C
SYS_P, SYS_C = "You are the lead agent. " + C("sysParent"), "You are the research sub-agent. " + C("sysChild")
ANSWER = "Paris is 21C. Do NOT book the outdoor venue: storm warning after 18:00. " + C("childFinal")

CHILD_CALL = {"content": "", "tool_calls": [{"name": "get_weather", "arguments": {"city": "Paris"}}]}
CHILD_FINAL = {"content": ANSWER}
PARENT = [{"content": "", "tool_calls": [{"name": "ask_researcher", "arguments": {"input": "Check Paris. " + C("task")}}]},
          {"content": "lead-final " + C("parentFinal")}]

# what the child's model does (its whole script)
CHILD_FAULTS = {
    "none": [CHILD_CALL, CHILD_FINAL],
    "answer_truncated": [CHILD_CALL, {"content": ANSWER, "truncate": 14}],
    "answer_empty": [CHILD_CALL, {"raw": ""}],
    "think_only": [CHILD_CALL, {"raw": "<think>\nstorm warning, must say no\n</think>\n\n"}],
    "call_truncated": [{**copy.deepcopy(CHILD_CALL), "truncate": 14}, CHILD_FINAL],
    "call_malformed": [{"raw": '<tool_call>\n{"name": "get_weather", "arguments": {"city": "Paris"\n</tool_call>'}, CHILD_FINAL],
    "engine_error": [CHILD_CALL, {"content": ANSWER, "error_after": 5}],
}


def script(child_actions):
    httpx.post(base + "/puppet/reset")
    httpx.post(base + "/puppet/script", json={"rules": [
        {"match": re.escape(C("sysChild")), "actions": copy.deepcopy(child_actions)},
        {"match": re.escape(C("sysParent")), "actions": copy.deepcopy(PARENT)}],
        "default": {"content": "UNSCRIPTED"}})


def mk_sdk():
    from agents import Agent, OpenAIChatCompletionsModel, Runner, function_tool, set_tracing_disabled
    from openai import AsyncOpenAI
    set_tracing_disabled(True)

    @function_tool(description_override="Get weather.")
    def get_weather(city: str) -> str:
        return CH.run_tool("get_weather", {"city": city})

    def mdl():
        return OpenAIChatCompletionsModel(model=MODEL, openai_client=AsyncOpenAI(base_url=base + "/v1", api_key="x", max_retries=0))

    child = Agent(name="researcher", instructions=SYS_C, tools=[get_weather], model=mdl())
    parent = Agent(name="lead", instructions=SYS_P, model=mdl(),
                   tools=[child.as_tool(tool_name="ask_researcher", tool_description="Ask the research sub-agent.")])
    return lambda q: asyncio.run(Runner.run(parent, q, max_turns=6)).final_output


def mk_langgraph(child_stream):
    from langchain_core.tools import tool
    from langchain_openai import ChatOpenAI
    from langgraph.prebuilt import create_react_agent

    @tool(description="Get weather.")
    def get_weather(city: str) -> str:
        return CH.run_tool("get_weather", {"city": city})

    def llm(stream):
        return ChatOpenAI(model=MODEL, base_url=base + "/v1", api_key="x", streaming=stream, max_retries=0)

    child = create_react_agent(llm(child_stream), [get_weather], prompt=SYS_C)

    @tool(description="Ask the research sub-agent.")
    def ask_researcher(input: str) -> str:
        return child.invoke({"messages": [("user", input)]}, {"recursion_limit": 12})["messages"][-1].content

    parent = create_react_agent(llm(False), [ask_researcher], prompt=SYS_P)
    return lambda q: parent.invoke({"messages": [("user", q)]}, {"recursion_limit": 12})["messages"][-1].content


SYSTEMS = {"agents-sdk as_tool": mk_sdk, "langgraph child-as-tool": lambda: mk_langgraph(False),
           "langgraph child-as-tool (child streams)": lambda: mk_langgraph(True)}

if __name__ == "__main__":
    res = {}
    for sname, mk in SYSTEMS.items():
        print("=" * 100 + "\n" + sname)
        for fname, child_actions in CHILD_FAULTS.items():
            script(child_actions)
            out = err = None
            try:
                out = mk()("Should we book the outdoor venue? " + C("user"))
            except Exception as e:  # noqa
                err = f"{type(e).__name__}: {str(e)[:160]}".replace("\n", " ")
            tr = httpx.get(base + "/puppet/trace", timeout=60).json()
            child = [r for r in tr if C("sysChild") in r["prompt_text"]]
            parent = [r for r in tr if C("sysParent") in r["prompt_text"]]
            seen = None
            if len(parent) >= 2:
                m = re.findall(r"<tool_response>\n(.*?)\n?</tool_response>", parent[-1]["prompt_text"], re.S)
                seen = m[-1] if m else None
            child_fin = [r["finish"].split(".")[-1].lower() for r in child]
            faithful = seen is not None and C("childFinal") in seen
            if fname == "none":
                verdict = "ok" if faithful else "BROKEN BASELINE"
            elif err:
                verdict = "loud (exception at top level)"
            elif seen is None:
                verdict = "parent never continued"
            elif faithful:
                verdict = "child continued and produced its scripted answer"
            elif re.search(r"error|exception|truncat|incomplete|length|max.?tokens", seen, re.I):
                verdict = "fault visible to parent's model (as text)"
            else:
                verdict = "SILENT: fault became an ordinary tool result"
            print(f"  {fname:17s} child finish={child_fin!s:28s} -> {verdict}\n"
                  f"  {'':17s} parent's model saw: {seen!r:.150}\n"
                  f"  {'':17s} top-level result  : {(err or out)!r:.110}", flush=True)
            res[f"{sname}|{fname}"] = {"child_finish": child_fin, "parent_saw": seen, "out": out, "err": err, "verdict": verdict}
    json.dump(res, open("/bulk/agent-serving/run/t6_results.json", "w"), ensure_ascii=False, indent=1)
