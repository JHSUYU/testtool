"""Semantic Kernel (semantic-kernel 1.47.0, Python) as a conversation driver.  Only documented public API.

  model     OpenAIChatCompletion(ai_model_id=..., async_client=AsyncOpenAI(base_url=base + "/v1", ...))  -> Chat Completions
  agent     ChatCompletionAgent(service=..., instructions=..., plugins=[...], function_choice_behavior=
            FunctionChoiceBehavior.Auto(maximum_auto_invoke_attempts=MAXC)): the connector's own auto-invocation loop
            (after MAXC rounds that all end in calls get_response() makes one more request without tools; invoke_stream() just ends)
  tools     the probe functions, decorated with kernel_function, in one KernelPlugin named "tools".  A kernel function
            always lives in a plugin and is advertised to the model under its fully qualified name "<plugin>-<function>"
            (KernelFunctionMetadata.fully_qualified_name; no setting of FunctionChoiceBehavior or of the connector changes
            that), so the names on the wire are tools-get_weather, tools-lookup, tools-ping  ->  Driver.tool_alias.
            (A call by the bare function name is executed too: Kernel.get_function(None, name) searches every plugin.)
  session   one ChatHistoryAgentThread per conversation, passed as thread= to every invocation
  tool      the helper ChatCompletionAgent (backend Cb) is passed in the lead's plugins=[...]: Semantic Kernel's
            agent-as-plugin.  Every Agent carries a kernel function named after the agent (Agent.model_post_init) that calls
            its get_response() on a new thread; the plugin is named after the agent as well, so with name="ask_helper" the
            tool on the wire is "ask_helper-ask_helper" with arguments `messages` (required) and `instructions_override`.
            The helper is always invoked with get_response(), i.e. without streaming, also when the lead streams.
  switch    from the second user turn on a second lead agent on backend Cb continues the conversation: the thread's messages
            go through ChatHistory.serialize() -> ChatHistory.restore_chat_history() into a ChatHistoryAgentThread with the
            same thread id.
  stream    invoke_stream(..., on_intermediate_message=...) consumed to the end; the text of the last model round is the
            answer (the callback receives the call / result messages of every earlier round).  Otherwise get_response().

Semantic Kernel does not raise when the model's answer is cut by the token limit: the returned message only carries
finish_reason (ChatMessageContent.finish_reason == FinishReason.LENGTH).  The driver reports that field as the turn's
failure (see `check`).  With invoke_stream() the field is on the yielded chunks, and the agent only yields chunks that have
items or usage, so a final chunk with an empty delta (and its finish_reason) never reaches the application.
"""
from .common import ASK, MAXC, SYS_C, SYS_P, call, probes

TOPOLOGIES = ("single", "tool", "switch")
BUILTIN_DELEGATION = True           # topology "tool": a ChatCompletionAgent in the plugins of another agent
PLUGIN = "tools"
TOOL_ALIAS = {f"{PLUGIN}-{n}": n for n in ("get_weather", "lookup", "ping")}      # name on the wire -> probe tool
DELEG = f"{ASK}-{ASK}"              # <plugin = helper agent's name>-<function = helper agent's name>


def make(topology, P, Cb, stream, compact=False):
    from openai import AsyncOpenAI
    from semantic_kernel.agents import ChatCompletionAgent, ChatHistoryAgentThread
    from semantic_kernel.connectors.ai import FunctionChoiceBehavior
    from semantic_kernel.connectors.ai.open_ai import OpenAIChatCompletion
    from semantic_kernel.contents import ChatHistory
    from semantic_kernel.contents.utils.finish_reason import FinishReason
    from semantic_kernel.functions import KernelPlugin, kernel_function

    from .drivers import Driver, _loop_runner
    run = _loop_runner()

    def service(b):
        return OpenAIChatCompletion(ai_model_id=b[1], async_client=AsyncOpenAI(base_url=b[0] + "/v1", api_key="x", max_retries=0, timeout=40))

    def tools(agent):
        return KernelPlugin(name=PLUGIN, functions=[kernel_function(f) for f in probes(agent)])

    def auto():
        return FunctionChoiceBehavior.Auto(maximum_auto_invoke_attempts=MAXC)

    def lead(b, plugins):
        return ChatCompletionAgent(service=service(b), name="lead", description="Lead agent.", instructions=SYS_P, plugins=plugins,
                                   function_choice_behavior=auto())
    plugins = [tools("P")]
    if topology == "tool":
        helper = ChatCompletionAgent(service=service(Cb), name=ASK, description="Ask the helper agent to do a task.", instructions=SYS_C,
                                     plugins=[tools("C")], function_choice_behavior=auto())
        plugins = plugins + [helper]
    st = {"t": 0, "a": lead(P, plugins), "thread": ChatHistoryAgentThread()}

    def check(finish):
        # the library's only sign of an answer cut by the token limit (or withheld by a content filter)
        if finish in (FinishReason.LENGTH, FinishReason.CONTENT_FILTER):
            raise RuntimeError(f"Semantic Kernel returned an incomplete answer: finish_reason={finish.value}")

    def turn(q):
        async def go():
            st["t"] += 1
            if topology == "switch" and st["t"] == 2:
                # the stored conversation, serialised and restored, continues on the other backend
                old = st["thread"]
                saved = ChatHistory(messages=[m async for m in old.get_messages()]).serialize()
                st["thread"] = ChatHistoryAgentThread(chat_history=ChatHistory.restore_chat_history(saved), thread_id=old.id)
                st["a"] = lead(Cb, [tools("P")])
            a, thread = st["a"], st["thread"]
            if not stream:
                r = await a.get_response(messages=q, thread=thread)
                check(r.message.finish_reason)
                return r.message.content
            last = {"text": [], "finish": None}

            async def earlier_round(_msg):          # a call / result message of a round that is now complete
                last["text"], last["finish"] = [], None
            async for r in a.invoke_stream(messages=q, thread=thread, on_intermediate_message=earlier_round):
                last["text"].append(r.message.content or "")
                last["finish"] = r.message.finish_reason or last["finish"]
            check(last["finish"])
            return "".join(last["text"])
        return run(go())
    d = Driver(turn, lambda task: call(DELEG, messages=task))
    d.tool_alias = dict(TOOL_ALIAS)
    return d
