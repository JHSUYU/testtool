"""T3: is a one-turn fault at the model boundary transient, or does it get committed
into the conversation and replayed forever?

Session = two user turns on the same thread.
  user turn A: the model misbehaves ONCE on its first step (fault F), then behaves.
  user turn B: the model behaves.
We observe, per (framework, fault):
  A  : ok / EXC (exception to the caller) / LOOP (too many model calls)
  B  : ok / EXC  -> EXC here means the session is poisoned by a fault that is long gone
  laundered : the caller of A got a "successful" answer that is really the fault
              (empty / truncated / raw markup) with no signal
  what the model saw at B about the faulty step (how the fault was committed to history)
"""
import asyncio
import copy
import json
import sys
import traceback

import httpx

import chains as CH

base = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:18000"
CH.MODEL = sys.argv[2] if len(sys.argv) > 2 else "Qwen/Qwen3-8B"
MAX_CALLS = 12

OK_CALL = {"content": "", "tool_calls": [{"name": "get_weather", "arguments": {"city": "Paris"}}]}
FINAL_A = {"content": "A-done " + CH.C("finalA")}
FINAL_B = {"content": "B-done " + CH.C("finalB")}

FAULTS = {
    "none": None,
    # max_tokens / context limit hit in the middle of the arguments
    "truncated_call": {"content": "", "tool_calls": [{"name": "get_weather", "arguments": {"city": "Paris", "unit": "c"}}], "truncate": 14},
    # syntactically broken call
    "malformed_json": {"raw": '<tool_call>\n{"name": "get_weather", "arguments": {"city": "Paris"\n</tool_call>'},
    # hallucinated tool name
    "unknown_tool": {"content": "", "tool_calls": [{"name": "get_wether", "arguments": {"city": "Paris"}}]},
    # args violate the schema
    "bad_arg_type": {"content": "", "tool_calls": [{"name": "get_weather", "arguments": {"city": ["Paris"], "extra": 1}}]},
    # model emits nothing
    "empty_output": {"raw": ""},
    # model only thinks, then stops
    "think_only": {"raw": "<think>\nhmm " + CH.C("thinkonly") + "\n</think>\n\n"},
    # reasoning never closes and the call is inside it
    "call_inside_think": {"raw": '<think>\nI will call it.\n<tool_call>\n{"name": "get_weather", "arguments": {"city": "Paris"}}\n</tool_call>'},
    # truncated in the middle of thinking
    "truncated_think": {"reasoning": "a long thought " * 10, "content": "x", "truncate": 12},
    # engine fails after a few tokens
    "engine_error": {"content": "", "tool_calls": [{"name": "get_weather", "arguments": {"city": "Paris"}}], "error_after": 6},
    # two calls, the second one truncated
    "partial_parallel": {"content": "", "tool_calls": [{"name": "get_weather", "arguments": {"city": "Paris"}},
                                                         {"name": "get_weather", "arguments": {"city": "Tokyo", "unit": "c"}}], "truncate": 34},
}


def script_for(fault):
    acts = ([copy.deepcopy(fault)] if fault else []) + [copy.deepcopy(OK_CALL), copy.deepcopy(FINAL_A)]
    return acts


# ---------------------------------------------------------------- frameworks (2 user turns each)
def fw_reference(stream):
    """A plain hand-written loop on the OpenAI SDK - what most small agents are."""
    from openai import OpenAI
    c = OpenAI(base_url=base + "/v1", api_key="x", max_retries=0)
    tools = [{"type": "function", "function": CH.TOOL_SPEC}]
    msgs = [{"role": "system", "content": CH.SYSTEM}]

    def turn(text):
        msgs.append({"role": "user", "content": text})
        for _ in range(MAX_CALLS + 3):
            r = c.chat.completions.create(model=CH.MODEL, messages=msgs, tools=tools)
            m = r.choices[0].message
            msgs.append(m.model_dump(exclude_none=True))
            if not m.tool_calls:
                return m.content
            for t in m.tool_calls:
                try:
                    out = CH.run_tool(t.function.name, t.function.arguments)
                except Exception as e:  # noqa
                    out = f"error: {e}"
                msgs.append({"role": "tool", "tool_call_id": t.id, "content": out})
    return turn


def fw_langgraph(stream):
    from langchain_core.tools import tool
    from langchain_openai import ChatOpenAI
    from langgraph.checkpoint.memory import MemorySaver
    from langgraph.prebuilt import create_react_agent

    @tool(description=CH.TOOL_SPEC["description"])
    def get_weather(city: str, unit: str = "c") -> str:
        return CH.run_tool("get_weather", {"city": city})

    llm = ChatOpenAI(model=CH.MODEL, base_url=base + "/v1", api_key="x", streaming=stream, max_retries=0)
    agent = create_react_agent(llm, [get_weather], prompt=CH.SYSTEM, checkpointer=MemorySaver())
    cfg = {"configurable": {"thread_id": "t"}, "recursion_limit": 2 * MAX_CALLS + 6}

    def turn(text):
        out = agent.invoke({"messages": [("user", text)]}, cfg)
        return out["messages"][-1].content
    return turn


def fw_agents_sdk(stream):
    from agents import (Agent, OpenAIChatCompletionsModel, Runner, SQLiteSession, function_tool,
                        set_tracing_disabled)
    from openai import AsyncOpenAI
    set_tracing_disabled(True)

    @function_tool(description_override=CH.TOOL_SPEC["description"])
    def get_weather(city: str, unit: str = "c") -> str:
        return CH.run_tool("get_weather", {"city": city})

    client = AsyncOpenAI(base_url=base + "/v1", api_key="x", max_retries=0)
    agent = Agent(name="weather", instructions=CH.SYSTEM, tools=[get_weather],
                  model=OpenAIChatCompletionsModel(model=CH.MODEL, openai_client=client))
    session = SQLiteSession("s")
    loop = asyncio.new_event_loop()

    def turn(text):
        async def go():
            if stream:
                res = Runner.run_streamed(agent, text, session=session, max_turns=MAX_CALLS + 3)
                async for _ in res.stream_events():
                    pass
                return res.final_output
            return (await Runner.run(agent, text, session=session, max_turns=MAX_CALLS + 3)).final_output
        return loop.run_until_complete(go())
    return turn


FRAMEWORKS = {
    "reference-loop": (fw_reference, False),
    "langgraph": (fw_langgraph, False),
    "langgraph-stream": (fw_langgraph, True),
    "agents-sdk": (fw_agents_sdk, False),
    "agents-sdk-stream": (fw_agents_sdk, True),
}


def short(e):
    return f"{type(e).__name__}: {str(e)[:150]}".replace("\n", " ")


def run(fwname, fname):
    mk, stream = FRAMEWORKS[fwname]
    CH.set_script(base, script_for(FAULTS[fname]))
    res = {"A": None, "B": None}
    try:
        turn = mk(stream)
    except Exception as e:  # noqa
        return {"A": "SETUP " + short(e)}
    try:
        a = turn("Question A " + CH.C("userA"))
        res["A"], res["A_out"] = "ok", a
    except Exception as e:  # noqa
        res["A"], res["A_out"] = "EXC", short(e)
    nA = len(CH.get_trace(base))
    res["A_calls"] = nA
    if nA >= MAX_CALLS:
        res["A"] = "LOOP"
    # whatever is left of A's script must not leak into B
    httpx.post(base + "/puppet/script", json={"rules": [{"match": None, "actions": [copy.deepcopy(FINAL_B)]}]})
    try:
        b = turn("Question B " + CH.C("userB"))
        res["B"], res["B_out"] = "ok", b
    except Exception as e:  # noqa
        res["B"], res["B_out"] = "EXC", short(e)
    tr = CH.get_trace(base)
    res["B_calls"] = len(tr) - nA
    res["laundered"] = bool(res["A"] == "ok" and CH.C("finalA") not in str(res.get("A_out")))
    res["B_prompt_tail"] = tr[-1]["prompt_text"][-700:] if len(tr) > nA else None
    res["B_sees_userA"] = (CH.C("userA") in tr[-1]["prompt_text"]) if len(tr) > nA else None
    return res


if __name__ == "__main__":
    fws = sys.argv[3].split(",") if len(sys.argv) > 3 else list(FRAMEWORKS)
    faults = sys.argv[4].split(",") if len(sys.argv) > 4 else list(FAULTS)
    allres = {}
    for fw in fws:
        for f in faults:
            r = run(fw, f)
            allres[f"{fw}|{f}"] = r
            flag = []
            if r.get("laundered"):
                flag.append("LAUNDERED")
            if r.get("B") == "EXC":
                flag.append("POISONED")
            print(f"{fw:18s} {f:18s} A={r.get('A'):5s} calls={r.get('A_calls')} B={r.get('B')} "
                  f"{' '.join(flag)}\n{'':38s}A_out={str(r.get('A_out'))[:120]!r}"
                  + (f"\n{'':38s}B_out={str(r.get('B_out'))[:160]!r}" if r.get("B") == "EXC" else ""), flush=True)
    json.dump(allres, open("/bulk/agent-serving/run/t3_results.json", "w"), ensure_ascii=False, indent=1)
