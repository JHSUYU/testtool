"""Chain drivers: real agent frameworks / SDK loops on top of a puppet backend.
Every driver exposes run(question) -> final text (or raises).  Tools are PROBES: they
record exactly what was executed, and their result is a pure function of the arguments,
so the true history can be reconstructed from the model script alone.
"""
import asyncio
import hashlib
import json

MAXC = 8
SYSTEM = "You are an agent. CANARY_sys_XQZ"
EXEC = []          # (name, args-with-defaults) in execution order


def C(tag):
    return f"CANARY_{tag}_XQZ"


DEFAULTS = {"get_weather": {"unit": "c"}, "lookup": {"limit": 5, "exact": False, "filters": None}, "ping": {}}
REQUIRED = {"get_weather": ["city"], "lookup": ["query"], "ping": []}


def canon(name, args):
    return {**DEFAULTS.get(name, {}), **args}


def result(name, args):
    h = hashlib.md5(json.dumps([name, args], sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:8]
    return f"{name} ok " + C("res" + h)


def _rec(name, args):
    EXEC.append((name, args))
    return result(name, args)


def p_get_weather(city, unit="c"):
    return _rec("get_weather", {"city": city, "unit": unit})


def p_lookup(query, limit=5, exact=False, filters=None):
    return _rec("lookup", {"query": query, "limit": limit, "exact": exact, "filters": filters})


def p_ping():
    return _rec("ping", {})


PROBES = {"get_weather": p_get_weather, "lookup": p_lookup, "ping": p_ping}
TOOLS = [
    {"type": "function", "function": {"name": "get_weather", "description": "Get weather for a city.",
     "parameters": {"type": "object", "properties": {"city": {"type": "string"}, "unit": {"type": "string"}}, "required": ["city"]}}},
    {"type": "function", "function": {"name": "lookup", "description": "Look something up.",
     "parameters": {"type": "object", "properties": {"query": {"type": "string"}, "limit": {"type": "integer"},
                                                      "exact": {"type": "boolean"}, "filters": {"type": "object"}}, "required": ["query"]}}},
    {"type": "function", "function": {"name": "ping", "description": "Ping.", "parameters": {"type": "object", "properties": {}}}},
]


def exec_tool(name, args_json):
    """What a typical hand-written loop does with a tool call."""
    try:
        args = json.loads(args_json) if isinstance(args_json, str) else args_json
        if not isinstance(args, dict):
            return "error: arguments must be an object"
        return PROBES[name](**args)
    except Exception as e:  # noqa
        return f"error: {type(e).__name__}: {e}"[:200]


# ---------------------------------------------------------------- hand-written loop, OpenAI SDK
def mk_raw(base, model, stream):
    from openai import OpenAI
    c = OpenAI(base_url=base + "/v1", api_key="x", max_retries=0, timeout=40)

    def run(q):
        msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": q}]
        for _ in range(MAXC):
            if not stream:
                m = c.chat.completions.create(model=model, messages=msgs, tools=TOOLS).choices[0].message
                d = m.model_dump(exclude_none=True)
                content, calls = m.content, [(t.id, t.function.name, t.function.arguments) for t in (m.tool_calls or [])]
            else:
                content, acc = "", {}
                for ch in c.chat.completions.create(model=model, messages=msgs, tools=TOOLS, stream=True):
                    if not ch.choices:
                        continue
                    dl = ch.choices[0].delta
                    content += dl.content or ""
                    for tc in dl.tool_calls or []:
                        a = acc.setdefault(tc.index, {"id": "", "name": "", "arguments": ""})
                        a["id"] = tc.id or a["id"]
                        a["name"] += (tc.function.name or "") if tc.function else ""
                        a["arguments"] += (tc.function.arguments or "") if tc.function else ""
                calls = [(a["id"], a["name"], a["arguments"]) for _, a in sorted(acc.items())]
                d = {"role": "assistant", "content": content or None}
                if calls:
                    d["tool_calls"] = [{"id": i, "type": "function", "function": {"name": n, "arguments": a}} for i, n, a in calls]
            msgs.append(d)
            if not calls:
                return content
            for i, n, a in calls:
                msgs.append({"role": "tool", "tool_call_id": i, "content": exec_tool(n, a)})
        raise RuntimeError("runaway loop")
    return run


# ---------------------------------------------------------------- hand-written loop, LiteLLM SDK
def mk_litellm(base, model, stream):
    import litellm
    litellm.suppress_debug_info = True
    kw = dict(model="hosted_vllm/" + model, api_base=base + "/v1", api_key="x", tools=TOOLS, num_retries=0, timeout=40)

    def run(q):
        msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": q}]
        for _ in range(MAXC):
            if stream:
                chunks = list(litellm.completion(messages=msgs, stream=True, **kw))
                m = litellm.stream_chunk_builder(chunks, messages=msgs).choices[0].message
            else:
                m = litellm.completion(messages=msgs, **kw).choices[0].message
            msgs.append(m.model_dump(exclude_none=True))
            if not m.tool_calls:
                return m.content
            for t in m.tool_calls:
                msgs.append({"role": "tool", "tool_call_id": t.id, "content": exec_tool(t.function.name, t.function.arguments)})
        raise RuntimeError("runaway loop")
    return run


# ---------------------------------------------------------------- LangGraph prebuilt ReAct agent
def mk_langgraph(base, model, stream):
    from langchain_core.tools import tool
    from langchain_openai import ChatOpenAI
    from langgraph.prebuilt import create_react_agent

    @tool(description="Get weather for a city.")
    def get_weather(city: str, unit: str = "c") -> str:
        return p_get_weather(city, unit)

    @tool(description="Look something up.")
    def lookup(query: str, limit: int = 5, exact: bool = False, filters: dict | None = None) -> str:
        return p_lookup(query, limit, exact, filters)

    @tool(description="Ping.")
    def ping() -> str:
        return p_ping()

    agent = create_react_agent(ChatOpenAI(model=model, base_url=base + "/v1", api_key="x", streaming=stream, max_retries=0, timeout=40),
                               [get_weather, lookup, ping], prompt=SYSTEM)
    return lambda q: agent.invoke({"messages": [("user", q)]}, {"recursion_limit": 2 * MAXC + 2})["messages"][-1].content


# ---------------------------------------------------------------- OpenAI Agents SDK
def mk_agents(base, model, stream):
    from agents import Agent, OpenAIChatCompletionsModel, Runner, function_tool, set_tracing_disabled
    from openai import AsyncOpenAI
    set_tracing_disabled(True)

    @function_tool(description_override="Get weather for a city.", strict_mode=False)
    def get_weather(city: str, unit: str = "c") -> str:
        return p_get_weather(city, unit)

    @function_tool(description_override="Look something up.", strict_mode=False)
    def lookup(query: str, limit: int = 5, exact: bool = False, filters: dict | None = None) -> str:
        return p_lookup(query, limit, exact, filters)

    @function_tool(description_override="Ping.", strict_mode=False)
    def ping() -> str:
        return p_ping()

    loop = asyncio.new_event_loop()
    agent = Agent(name="a", instructions=SYSTEM, tools=[get_weather, lookup, ping],
                  model=OpenAIChatCompletionsModel(model=model, openai_client=AsyncOpenAI(base_url=base + "/v1", api_key="x", max_retries=0, timeout=40)))

    def run(q):
        async def go():
            if stream:
                r = Runner.run_streamed(agent, q, max_turns=MAXC)
                async for _ in r.stream_events():
                    pass
                return r.final_output
            return (await Runner.run(agent, q, max_turns=MAXC)).final_output
        return loop.run_until_complete(go())
    return run


# ---------------------------------------------------------------- more frameworks (installed in /bulk/agent-serving/venv2)
def _fns():
    def get_weather(city: str, unit: str = "c") -> str:
        """Get weather for a city."""
        return p_get_weather(city, unit)

    def lookup(query: str, limit: int = 5, exact: bool = False, filters: dict | None = None) -> str:
        """Look something up."""
        return p_lookup(query, limit, exact, filters)

    def ping() -> str:
        """Ping."""
        return p_ping()
    return [get_weather, lookup, ping]


def mk_pydanticai(base, model, stream):
    from pydantic_ai import Agent
    from pydantic_ai.models.openai import OpenAIChatModel
    from pydantic_ai.providers.openai import OpenAIProvider
    from openai import AsyncOpenAI
    loop = asyncio.new_event_loop()
    m = OpenAIChatModel(model, provider=OpenAIProvider(openai_client=AsyncOpenAI(base_url=base + "/v1", api_key="x", max_retries=0, timeout=40)))
    agent = Agent(m, system_prompt=SYSTEM, tools=_fns(), retries=1)

    def run(q):
        async def go():
            if stream:
                async with agent.run_stream(q) as r:
                    return await r.get_output()
            return (await agent.run(q)).output
        return loop.run_until_complete(go())
    return run


def mk_llamaindex(base, model, stream):
    from llama_index.core.agent.workflow import FunctionAgent
    from llama_index.core.tools import FunctionTool
    from llama_index.llms.openai_like import OpenAILike
    loop = asyncio.new_event_loop()
    llm = OpenAILike(model=model, api_base=base + "/v1", api_key="x", is_chat_model=True, is_function_calling_model=True, timeout=40, max_retries=0)
    agent = FunctionAgent(tools=[FunctionTool.from_defaults(fn=f) for f in _fns()], llm=llm, system_prompt=SYSTEM, streaming=stream)

    def run(q):
        async def go():
            return str(await agent.run(user_msg=q, max_iterations=MAXC))
        return loop.run_until_complete(go())
    return run


def mk_autogen(base, model, stream):
    from autogen_agentchat.agents import AssistantAgent
    from autogen_ext.models.openai import OpenAIChatCompletionClient
    loop = asyncio.new_event_loop()
    client = OpenAIChatCompletionClient(model=model, base_url=base + "/v1", api_key="x", max_retries=0, timeout=40,
                                        model_info={"vision": False, "function_calling": True, "json_output": False, "family": "unknown",
                                                    "structured_output": False, "multiple_system_messages": True})

    def run(q):
        async def go():
            agent = AssistantAgent("a", model_client=client, tools=_fns(), system_message=SYSTEM, max_tool_iterations=MAXC, model_client_stream=stream)
            res = await agent.run(task=q)
            c = res.messages[-1].content
            return c if isinstance(c, str) else str(c)
        return loop.run_until_complete(go())
    return run


DRIVERS = {
    "raw": mk_raw, "raw-stream": mk_raw,
    "litellm": mk_litellm, "litellm-stream": mk_litellm,
    "langgraph": mk_langgraph, "langgraph-stream": mk_langgraph,
    "agents": mk_agents, "agents-stream": mk_agents,
}
DRIVERS2 = {
    "pydanticai": mk_pydanticai, "pydanticai-stream": mk_pydanticai,
    "llamaindex": mk_llamaindex, "llamaindex-stream": mk_llamaindex,
    "autogen": mk_autogen, "autogen-stream": mk_autogen,
}


def make(name, base, model):
    return {**DRIVERS, **DRIVERS2}[name](base, model, name.endswith("-stream"))
