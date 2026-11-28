"""Unmodified agent frameworks as conversation drivers.

make(framework, topology, P, Cb, stream, compact=False) -> driver with
  .turn(user_text) -> final text of that user turn (the driver keeps the session between turns)
  .deleg(task)     -> the tool call by which the lead model delegates in this framework / topology
  .topologies      -> which of {"single", "tool", "handoff"} the framework supports here
P and Cb are (base_url, model) of the lead's and the helper's backend; they may differ (cross-chain).

Topologies
  single   one agent
  tool     the helper is exposed to the lead as a tool (agent-as-tool): the helper has its own history
  handoff  control is transferred to the helper, which continues on the lead's history
  switch   one agent, one session; from the second user turn on the lead runs on the other backend (Cb):
           model fallback or routing in the middle of a conversation
compact=True turns on the framework's own way of bounding history (session item limit, summarisation middleware,
buffered model context, memory token limit).
"""
import asyncio
import uuid

from .common import ASK, MAXC, SYS_C, SYS_P, call, probes

SUPPORT = {"agents": ("single", "tool", "handoff", "switch"), "langgraph": ("single", "tool", "switch"), "pydanticai": ("single", "tool", "switch"),
           "autogen": ("single", "tool", "handoff", "switch"), "llamaindex": ("single", "tool", "handoff", "switch"),
           "echo": ("single", "tool", "switch")}
FALLBACK = ("echo+gw", "echo@responses+gw", "echo@anthropic+gw", "pydanticai", "langgraph")    # clients with a fallback policy in the chain
COMPACT = ("agents", "langgraph", "autogen", "llamaindex")     # frameworks with a built-in way to bound the history
VENV2 = ("pydanticai", "autogen", "llamaindex")
# API dialects each client can speak besides Chat Completions ("name@dialect" selects one)
DIALECTS = {"echo": ("responses", "anthropic"), "agents": ("responses",), "langgraph": ("responses", "anthropic"),
            "pydanticai": ("responses", "anthropic"), "llamaindex": ("responses",)}
# (AutoGen's Anthropic client does not run against the installed anthropic SDK: create() rejects its `temperature` argument)
DIALECT = "chat"                # set by make() for the driver being built
# Further frameworks live in their own modules conv/drv_<name>.py (lazy imports; they run in /bulk/agent-serving/venv3).
# Each module defines TOPOLOGIES, BUILTIN_DELEGATION and make(topology, P, Cb, stream, compact) -> Driver.
EXTRA = {"smolagents": "smolagents", "strands": "strands", "agno": "agno", "haystack": "haystack", "adk": "google.adk",   # name -> import to probe
         # second batch (/bulk/agent-serving/venv4)
         "semantickernel": "semantic_kernel", "msagent": "agent_framework", "camel": "camel", "crewai": "crewai", "griptape": "griptape",
         "langroid": "langroid",
         # third batch (/bulk/agent-serving/venv5)
         "agentscope": "agentscope", "lcclassic": "langchain_classic",
         # fourth batch (/bulk/agent-serving/venv6)
         "ag2": "ag2", "qwenagent": "qwen_agent",
         # fifth batch (/bulk/agent-serving/venv7; vercelai runs a Node bridge under /bulk/agent-serving/node)
         "autogen02": "autogen", "anthropicsdk": "anthropic", "praisonai": "praisonaiagents", "vercelai": "httpx",
         # sixth batch: JavaScript clients behind a Node bridge (same protocol as vercelai)
         "openaiagentsjs": "httpx", "langgraphjs": "httpx", "openainode": "httpx", "llamaindexts": "httpx"}
# (a BeeAI driver exists as drv_beeai.py.not-used: it has to switch off several library defaults to hold a scripted
#  conversation, so it does not meet the "unmodified framework" bar and is not part of the results)


def extra(base):
    import importlib
    return importlib.import_module("conv.drv_" + base)


GATEWAY = "http://127.0.0.1:4100"      # a LiteLLM proxy in front of the same backends ("name+gw" routes a client through it)


def split(framework):
    base, _, d = framework.replace("+gw", "").partition("@")
    return base, d or "chat"


def topologies(framework):
    base = split(framework)[0]
    t = SUPPORT[base] if base in SUPPORT else extra(base).TOPOLOGIES
    return t + ("fallback",) if framework in FALLBACK else t


class Driver:
    def __init__(self, turn, deleg, close=None):
        self.turn, self.deleg, self._close = turn, deleg, close


def _loop_runner():
    loop = asyncio.new_event_loop()
    return lambda coro: loop.run_until_complete(coro)


# ---------------------------------------------------------------- OpenAI Agents SDK
def mk_agents(topology, P, Cb, stream, compact):
    from agents import Agent, OpenAIChatCompletionsModel, Runner, SQLiteSession, function_tool, set_tracing_disabled
    from openai import AsyncOpenAI
    set_tracing_disabled(True)
    run = _loop_runner()

    def model(b):
        cl = AsyncOpenAI(base_url=b[0] + "/v1", api_key="x", max_retries=0, timeout=40)
        if DIALECT == "responses":
            from agents import OpenAIResponsesModel
            return OpenAIResponsesModel(model=b[1], openai_client=cl)
        return OpenAIChatCompletionsModel(model=b[1], openai_client=cl)

    def tools(agent):
        return [function_tool(f, strict_mode=False) for f in probes(agent)]
    child = Agent(name="helper", instructions=SYS_C, tools=tools("C"), model=model(Cb), handoff_description="Helper agent.")
    kw = {}
    if topology == "tool":
        kw["tools"] = tools("P") + [child.as_tool(tool_name=ASK, tool_description="Ask the helper agent to do a task.")]
    elif topology == "handoff":
        kw["tools"], kw["handoffs"] = tools("P"), [child]
    else:
        kw["tools"] = tools("P")
    parent = Agent(name="lead", instructions=SYS_P, model=model(P), **kw)
    parent2 = Agent(name="lead", instructions=SYS_P, model=model(Cb), **kw) if topology == "switch" else parent
    sid = "s" + uuid.uuid4().hex
    if compact:
        from agents import SessionSettings
        session = SQLiteSession(sid, session_settings=SessionSettings(limit=7))
    elif topology == "switch":
        import tempfile
        db = tempfile.mkdtemp(prefix="conv_sess_") + "/s.db"
        session = SQLiteSession(sid, db_path=db)
    else:
        session = SQLiteSession(sid)
    n = {"t": 0, "s": session}

    def turn(q):
        a = parent if n["t"] == 0 else parent2
        n["t"] += 1
        if topology == "switch" and n["t"] == 2:
            n["s"] = SQLiteSession(sid, db_path=db)          # the session is reopened from disk
        session = n["s"]

        async def go():
            if stream:
                r = Runner.run_streamed(a, q, max_turns=MAXC, session=session)
                async for _ in r.stream_events():
                    pass
                return r.final_output
            return (await Runner.run(a, q, max_turns=MAXC, session=session)).final_output
        return run(go())
    deleg = (lambda task: call(ASK, input=task)) if topology == "tool" else (lambda task: call("transfer_to_helper"))
    return Driver(turn, deleg)


# ---------------------------------------------------------------- LangChain / LangGraph (create_agent, checkpointer)
def mk_langgraph(topology, P, Cb, stream, compact):
    from langchain.agents import create_agent
    from langchain_core.tools import tool
    from langchain_openai import ChatOpenAI
    from langgraph.checkpoint.memory import InMemorySaver

    def model(b):
        if DIALECT == "anthropic":
            from langchain_anthropic import ChatAnthropic
            return ChatAnthropic(model=b[1], base_url=b[0], api_key="x", streaming=stream, max_retries=0, timeout=40, max_tokens=2048)
        kw = {"use_responses_api": True} if DIALECT == "responses" else {}
        return ChatOpenAI(model=b[1], base_url=b[0] + "/v1", api_key="x", streaming=stream, max_retries=0, timeout=40, **kw)
    child = create_agent(model(Cb), tools=probes("C"), system_prompt=SYS_C)

    @tool(ASK, description="Ask the helper agent to do a task.")
    def ask_helper(task: str) -> str:
        m = child.invoke({"messages": [("user", task)]}, {"recursion_limit": 2 * MAXC + 2})["messages"][-1]
        return m.text if hasattr(m, "text") and isinstance(m.text, str) else str(m.content)
    mw = []
    if compact:
        from langchain.agents.middleware import SummarizationMiddleware
        mw = [SummarizationMiddleware(model=model(P), trigger=("messages", 8), keep=("messages", 3))]
    if topology == "fallback":          # the library's own fallback middleware
        from langchain.agents.middleware import ModelFallbackMiddleware
        mw = mw + [ModelFallbackMiddleware(model(Cb))]
    saver, ptools = InMemorySaver(), probes("P") + ([ask_helper] if topology == "tool" else [])
    parent = create_agent(model(P), tools=ptools, system_prompt=SYS_P, checkpointer=saver, middleware=mw)
    parent2 = create_agent(model(Cb), tools=ptools, system_prompt=SYS_P, checkpointer=saver, middleware=mw) if topology == "switch" else parent
    cfg = {"configurable": {"thread_id": uuid.uuid4().hex}, "recursion_limit": 2 * MAXC + 6}
    n = {"t": 0}

    def turn(q):
        a = parent if n["t"] == 0 else parent2
        n["t"] += 1
        m = a.invoke({"messages": [("user", q)]}, cfg)["messages"][-1]
        return m.text if hasattr(m, "text") and isinstance(m.text, str) else str(m.content)
    return Driver(turn, lambda task: call(ASK, task=task))


# ---------------------------------------------------------------- Pydantic AI
def mk_pydanticai(topology, P, Cb, stream, compact):
    from openai import AsyncOpenAI
    from pydantic_ai import Agent
    from pydantic_ai.models.openai import OpenAIChatModel
    from pydantic_ai.providers.openai import OpenAIProvider
    run = _loop_runner()

    def model(b):
        if DIALECT == "anthropic":
            from anthropic import AsyncAnthropic
            from pydantic_ai.models.anthropic import AnthropicModel
            from pydantic_ai.providers.anthropic import AnthropicProvider
            return AnthropicModel(b[1], provider=AnthropicProvider(anthropic_client=AsyncAnthropic(base_url=b[0], api_key="x", max_retries=0, timeout=40)))
        cl = AsyncOpenAI(base_url=b[0] + "/v1", api_key="x", max_retries=0, timeout=40)
        if DIALECT == "responses":
            from pydantic_ai.models.openai import OpenAIResponsesModel
            return OpenAIResponsesModel(b[1], provider=OpenAIProvider(openai_client=cl))
        return OpenAIChatModel(b[1], provider=OpenAIProvider(openai_client=cl))
    child = Agent(model(Cb), system_prompt=SYS_C, tools=probes("C"), retries=1)

    async def drain(ctx, events):          # consuming the event stream makes every model request a streaming one
        async for _ in events:
            pass
    kw = {"event_stream_handler": drain} if stream else {}

    async def ask_helper(task: str) -> str:
        """Ask the helper agent to do a task."""
        return (await child.run(task, **kw)).output
    ptools = probes("P") + ([ask_helper] if topology == "tool" else [])
    lead_model = model(P)
    if topology == "fallback":          # the library's own fallback: the next model is tried when a request to the first one fails
        from pydantic_ai.models.fallback import FallbackModel
        lead_model = FallbackModel(model(P), model(Cb))
    parent = Agent(lead_model, system_prompt=SYS_P, tools=ptools, retries=1)
    parent2 = Agent(model(Cb), system_prompt=SYS_P, tools=ptools, retries=1) if topology == "switch" else parent
    hist = {"m": None, "t": 0}

    def turn(q):
        a = parent if hist["t"] == 0 else parent2
        hist["t"] += 1
        if topology == "switch" and hist["t"] == 2 and hist["m"] is not None:
            from pydantic_ai.messages import ModelMessagesTypeAdapter
            hist["m"] = ModelMessagesTypeAdapter.validate_json(ModelMessagesTypeAdapter.dump_json(hist["m"]))

        async def go():
            # run_stream() is documented to stop at the first text output, so streaming uses run() with an event handler,
            # the documented way to stream and still run the agent to completion
            r = await a.run(q, message_history=hist["m"], **kw)
            hist["m"] = r.all_messages()
            return r.output
        return run(go())
    return Driver(turn, lambda task: call(ASK, task=task))


# ---------------------------------------------------------------- AutoGen AgentChat
def mk_autogen(topology, P, Cb, stream, compact):
    from autogen_agentchat.agents import AssistantAgent
    from autogen_ext.models.openai import OpenAIChatCompletionClient
    run = _loop_runner()
    info = {"vision": False, "function_calling": True, "json_output": False, "family": "unknown", "structured_output": False,
            "multiple_system_messages": True}

    def client(b):
        if DIALECT == "anthropic":
            from autogen_ext.models.anthropic import AnthropicChatCompletionClient
            return AnthropicChatCompletionClient(model=b[1], base_url=b[0], api_key="x", max_retries=0, timeout=40, max_tokens=2048, model_info=info)
        return OpenAIChatCompletionClient(model=b[1], base_url=b[0] + "/v1", api_key="x", max_retries=0, timeout=40, model_info=info)
    st = {}

    def build():
        child = AssistantAgent("helper", model_client=client(Cb), tools=probes("C"), system_message=SYS_C, max_tool_iterations=MAXC,
                               model_client_stream=stream, description="Helper agent.")
        if topology == "tool":
            from autogen_agentchat.tools import AgentTool
            st["parent"] = AssistantAgent("lead", model_client=client(P), tools=probes("P") + [AgentTool(child, return_value_as_last_message=True)],
                                          system_message=SYS_P, max_tool_iterations=MAXC, model_client_stream=stream)
        elif topology == "handoff":
            from autogen_agentchat.conditions import MaxMessageTermination, TextMentionTermination
            from autogen_agentchat.teams import Swarm
            lead = AssistantAgent("lead", model_client=client(P), tools=probes("P"), handoffs=["helper"], system_message=SYS_P,
                                  max_tool_iterations=MAXC, model_client_stream=stream)
            st["parent"] = Swarm([lead, child], termination_condition=TextMentionTermination("done CANARY_") | MaxMessageTermination(40))
        else:
            ctx = {}
            if compact:
                from autogen_core.model_context import BufferedChatCompletionContext
                ctx = {"model_context": BufferedChatCompletionContext(buffer_size=6)}
            st["parent"] = AssistantAgent("lead", model_client=client(P), tools=probes("P"), system_message=SYS_P, max_tool_iterations=MAXC,
                                          model_client_stream=stream, **ctx)
            if topology == "switch":
                st["parent2"] = AssistantAgent("lead", model_client=client(Cb), tools=probes("P"), system_message=SYS_P, max_tool_iterations=MAXC,
                                               model_client_stream=stream)

    def turn(q):
        async def go():
            if "parent" not in st:
                build()
            st["t"] = st.get("t", 0) + 1
            if topology == "switch" and st["t"] == 2:
                import json as _json
                await st["parent2"].load_state(_json.loads(_json.dumps(await st["parent"].save_state())))
                st["parent"] = st["parent2"]
            res = await st["parent"].run(task=q)
            c = res.messages[-1].content
            return c if isinstance(c, str) else str(c)
        return run(go())
    deleg = (lambda task: call("helper", task=task)) if topology == "tool" else (lambda task: call("transfer_to_helper"))
    return Driver(turn, deleg)


# ---------------------------------------------------------------- LlamaIndex AgentWorkflow
def mk_llamaindex(topology, P, Cb, stream, compact):
    from llama_index.core.agent.workflow import AgentWorkflow, FunctionAgent
    from llama_index.core.tools import FunctionTool
    from llama_index.core.workflow import Context
    from llama_index.llms.openai_like import OpenAILike
    run = _loop_runner()

    def llm(b):
        if DIALECT == "responses":
            from llama_index.llms.openai import OpenAIResponses
            return OpenAIResponses(model=b[1], api_base=b[0] + "/v1", api_key="x", timeout=40, max_retries=0, context_window=60000)
        return OpenAILike(model=b[1], api_base=b[0] + "/v1", api_key="x", is_chat_model=True, is_function_calling_model=True, timeout=40, max_retries=0)

    def tools(agent):
        return [FunctionTool.from_defaults(fn=f) for f in probes(agent)]
    child = FunctionAgent(name="helper", description="Helper agent.", tools=tools("C"), llm=llm(Cb), system_prompt=SYS_C, streaming=stream)
    st = {}
    if topology == "handoff":
        lead = FunctionAgent(name="lead", description="Lead agent.", tools=tools("P"), llm=llm(P), system_prompt=SYS_P, streaming=stream,
                             can_handoff_to=["helper"])
        wf = AgentWorkflow(agents=[lead, child], root_agent="lead")
    else:
        extra = []
        if topology == "tool":
            async def ask_helper(task: str) -> str:
                """Ask the helper agent to do a task."""
                return str(await child.run(user_msg=task, max_iterations=MAXC))
            extra = [FunctionTool.from_defaults(async_fn=ask_helper, name=ASK)]
        wf = FunctionAgent(name="lead", description="Lead agent.", tools=tools("P") + extra, llm=llm(P), system_prompt=SYS_P, streaming=stream)
        if topology == "switch":
            st["wf2"] = FunctionAgent(name="lead", description="Lead agent.", tools=tools("P"), llm=llm(Cb), system_prompt=SYS_P, streaming=stream)

    def turn(q):
        async def go():
            if "mem" not in st:
                from llama_index.core.memory import Memory
                lim = {"token_limit": 420, "token_flush_size": 120, "chat_history_token_ratio": 1.0} if compact else {"token_limit": 60000}
                st["mem"] = Memory.from_defaults(session_id="s" + uuid.uuid4().hex, **lim)
                st["ctx"] = Context(wf)
            st["t"] = st.get("t", 0) + 1
            if topology == "switch" and st["t"] >= 2:
                if "ctx2" not in st:
                    st["ctx2"] = Context(st["wf2"])
                return str(await st["wf2"].run(user_msg=q, ctx=st["ctx2"], memory=st["mem"], max_iterations=MAXC))
            return str(await wf.run(user_msg=q, ctx=st["ctx"], memory=st["mem"], max_iterations=MAXC))
        return run(go())
    deleg = (lambda task: call(ASK, task=task)) if topology == "tool" else (lambda task: call("handoff", to_agent="helper", reason=task))
    return Driver(turn, deleg)


MAKERS = {"agents": mk_agents, "langgraph": mk_langgraph, "pydanticai": mk_pydanticai, "autogen": mk_autogen, "llamaindex": mk_llamaindex}


def make(framework, topology, P, Cb, stream, compact=False):
    global DIALECT
    base, DIALECT = split(framework)
    if topology not in topologies(framework):
        raise ValueError(f"{framework} has no {topology} topology here")
    if base in EXTRA:
        return extra(base).make(topology, P, Cb, stream, compact)
    if base == "echo":
        from . import echo
        return echo.make(DIALECT, topology, P, Cb, stream, compact)
    return MAKERS[base](topology, P, Cb, stream, compact)
