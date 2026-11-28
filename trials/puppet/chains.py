"""Different chains that run the *same* agent program against the puppet server.

Every chain implements the same 3-turn tool loop.  What the "model" does on
each turn is fixed by the puppet script, so any difference in what reaches the
model boundary is caused by the chain, not by the model.
"""
from __future__ import annotations

import json

import httpx

MODEL = None  # filled by driver


def C(tag):
    return f"CANARY_{tag}_XQZ"


SYSTEM = "You are a weather agent. " + C("sys")
USER = "Compare the weather. " + C("user")
TOOL_SPEC = {"name": "get_weather", "description": "Get weather for a city. " + C("tooldesc"),
             "parameters": {"type": "object", "properties": {"city": {"type": "string"}, "unit": {"type": "string"}},
                            "required": ["city"]}}


def run_tool(name, args):
    if isinstance(args, str):
        args = json.loads(args)
    return f"{args.get('city')}: 21C sunny. " + C("tool_" + str(args.get("city")))


# what the model "decides" on turns 1..3
SCRIPT = [
    {"reasoning": "Need Beijing first. " + C("think1"), "content": "Let me check Beijing. " + C("pre1"),
     "tool_calls": [{"name": "get_weather", "arguments": {"city": "北京", "unit": "c"}}]},
    {"reasoning": "Now two more. " + C("think2"), "content": "",
     "tool_calls": [{"name": "get_weather", "arguments": {"city": "Paris"}},
                    {"name": "get_weather", "arguments": {"city": "São Paulo", "unit": "c"}}]},
    {"reasoning": "Done. " + C("think3"), "content": "All sunny. " + C("final")},
]


# ---------------------------------------------------------------- raw OpenAI SDK
def chain_openai_chat(base, stream=False):
    from openai import OpenAI
    c = OpenAI(base_url=base + "/v1", api_key="x")
    tools = [{"type": "function", "function": TOOL_SPEC}]
    msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": USER}]
    for _ in range(6):
        if not stream:
            r = c.chat.completions.create(model=MODEL, messages=msgs, tools=tools)
            m = r.choices[0].message
            am = m.model_dump(exclude_none=True)   # echo back exactly what the server gave us
            tcs = m.tool_calls or []
            calls = [(t.id, t.function.name, t.function.arguments) for t in tcs]
        else:
            content, acc = "", {}
            for ch in c.chat.completions.create(model=MODEL, messages=msgs, tools=tools, stream=True):
                if not ch.choices:
                    continue
                d = ch.choices[0].delta
                content += d.content or ""
                for t in d.tool_calls or []:
                    e = acc.setdefault(t.index, {"id": None, "name": "", "args": ""})
                    e["id"] = t.id or e["id"]
                    e["name"] += t.function.name or ""
                    e["args"] += t.function.arguments or ""
            am = {"role": "assistant", "content": content}
            calls = [(e["id"], e["name"], e["args"]) for _, e in sorted(acc.items())]
            if calls:
                am["tool_calls"] = [{"id": i, "type": "function", "function": {"name": n, "arguments": a}} for i, n, a in calls]
        msgs.append(am)
        if not calls:
            return content if stream else m.content
        for i, n, a in calls:
            msgs.append({"role": "tool", "tool_call_id": i, "content": run_tool(n, a)})


# ---------------------------------------------------------------- OpenAI Responses API (stateless)
def chain_openai_responses(base):
    from openai import OpenAI
    c = OpenAI(base_url=base + "/v1", api_key="x")
    tools = [{"type": "function", **TOOL_SPEC}]
    items = [{"role": "user", "content": USER}]
    for _ in range(6):
        r = c.responses.create(model=MODEL, instructions=SYSTEM, input=items, tools=tools, store=False)
        calls = []
        for it in r.output:
            items.append(it.model_dump(exclude_none=True))
            if it.type == "function_call":
                calls.append(it)
        if not calls:
            return r.output_text
        for it in calls:
            items.append({"type": "function_call_output", "call_id": it.call_id, "output": run_tool(it.name, it.arguments)})


# ---------------------------------------------------------------- Anthropic Messages API served by vLLM
def chain_anthropic(base):
    import anthropic
    c = anthropic.Anthropic(base_url=base, api_key="x")
    tools = [{"name": TOOL_SPEC["name"], "description": TOOL_SPEC["description"], "input_schema": TOOL_SPEC["parameters"]}]
    msgs = [{"role": "user", "content": USER}]
    for _ in range(6):
        r = c.messages.create(model=MODEL, system=SYSTEM, messages=msgs, tools=tools, max_tokens=4096)
        msgs.append({"role": "assistant", "content": [b.model_dump(exclude_none=True) for b in r.content]})
        uses = [b for b in r.content if b.type == "tool_use"]
        if not uses:
            return "".join(b.text for b in r.content if b.type == "text")
        msgs.append({"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": b.id, "content": run_tool(b.name, b.input)} for b in uses]})


# ---------------------------------------------------------------- LiteLLM SDK in front of vLLM
def chain_litellm(base, stream=False):
    import litellm
    tools = [{"type": "function", "function": TOOL_SPEC}]
    msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": USER}]
    for _ in range(6):
        if stream:
            chunks = list(litellm.completion(model="hosted_vllm/" + MODEL, api_base=base + "/v1", api_key="x",
                                             messages=msgs, tools=tools, stream=True))
            r = litellm.stream_chunk_builder(chunks, messages=msgs)
        else:
            r = litellm.completion(model="hosted_vllm/" + MODEL, api_base=base + "/v1", api_key="x",
                                   messages=msgs, tools=tools)
        m = r.choices[0].message
        msgs.append(m.model_dump(exclude_none=True) if hasattr(m, "model_dump") else dict(m))
        if not m.tool_calls:
            return m.content
        for t in m.tool_calls:
            msgs.append({"role": "tool", "tool_call_id": t.id, "content": run_tool(t.function.name, t.function.arguments)})


# ---------------------------------------------------------------- LangGraph ReAct agent
def chain_langgraph(base, stream=False):
    from langchain_core.tools import tool
    from langchain_openai import ChatOpenAI
    from langgraph.prebuilt import create_react_agent

    @tool(description=TOOL_SPEC["description"])
    def get_weather(city: str, unit: str = "c") -> str:
        return run_tool("get_weather", {"city": city})

    llm = ChatOpenAI(model=MODEL, base_url=base + "/v1", api_key="x", streaming=stream)
    agent = create_react_agent(llm, [get_weather], prompt=SYSTEM)
    out = agent.invoke({"messages": [("user", USER)]})
    return out["messages"][-1].content


# ---------------------------------------------------------------- OpenAI Agents SDK
def chain_agents_sdk(base, api="chat"):
    import asyncio

    from agents import (Agent, OpenAIChatCompletionsModel, OpenAIResponsesModel, Runner, function_tool,
                        set_tracing_disabled)
    from openai import AsyncOpenAI
    set_tracing_disabled(True)

    @function_tool(description_override=TOOL_SPEC["description"])
    def get_weather(city: str, unit: str = "c") -> str:
        return run_tool("get_weather", {"city": city})

    client = AsyncOpenAI(base_url=base + "/v1", api_key="x")
    model = (OpenAIChatCompletionsModel if api == "chat" else OpenAIResponsesModel)(model=MODEL, openai_client=client)
    agent = Agent(name="weather", instructions=SYSTEM, tools=[get_weather], model=model)
    return asyncio.run(Runner.run(agent, USER)).final_output


CHAINS = {
    "openai-chat": lambda b: chain_openai_chat(b),
    "openai-chat-stream": lambda b: chain_openai_chat(b, stream=True),
    "openai-responses": chain_openai_responses,
    "anthropic-messages": chain_anthropic,
    "litellm": lambda b: chain_litellm(b),
    "litellm-stream": lambda b: chain_litellm(b, stream=True),
    "langgraph": lambda b: chain_langgraph(b),
    "langgraph-stream": lambda b: chain_langgraph(b, stream=True),
    "agents-sdk-chat": lambda b: chain_agents_sdk(b, "chat"),
    "agents-sdk-responses": lambda b: chain_agents_sdk(b, "responses"),
}


def set_script(base, actions):
    httpx.post(base + "/puppet/reset")
    httpx.post(base + "/puppet/script", json={"rules": [{"match": None, "actions": actions}]})


def get_trace(base):
    return httpx.get(base + "/puppet/trace", timeout=60).json()
