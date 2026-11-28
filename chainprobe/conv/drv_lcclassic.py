"""Classic LangChain AgentExecutor (langchain-classic 1.1.0 on langchain-openai 1.8.5) as a conversation driver.

This is the legacy agent runtime, not the LangGraph-based `create_agent` (that one is `langgraph` in drivers.py).
Only documented public API, used the way the docstrings show it:

  model       ChatOpenAI(model=..., base_url=base + "/v1", api_key="x", streaming=<stream>, max_retries=0, timeout=40)
  agent       create_tool_calling_agent(llm, tools, prompt) with the prompt of its docstring: system message,
              MessagesPlaceholder("chat_history"), ("human", "{input}"), MessagesPlaceholder("agent_scratchpad").
              The system message is passed as a SystemMessage object, so its text is not a template ("{" / "}" in it
              would otherwise be read as variables) and reaches the server exactly as SYS_P / SYS_C.
  executor    AgentExecutor(agent=..., tools=..., max_iterations=MAXC, handle_parsing_errors=False, verbose=False),
              defaults otherwise.  One of those defaults: a Runnable agent is wrapped with stream_runnable=True
              ("If `True` then underlying LLM is invoked in a streaming fashion"), so the executor always calls the
              model through .stream().  The request is non-streaming only because `streaming=False` is set explicitly
              on the model (langchain-core: "`self.streaming is False` on the instance" overrides .stream()); checked
              on the wire: "stream": false without --stream, true with it.  Leaving `streaming` out would stream.
  tools       StructuredTool.from_function(f) for the three probe functions (name, description, parameters and
              defaults come from the function)
  session     RunnableWithMessageHistory(executor, get_session_history, input_messages_key="input",
              history_messages_key="chat_history", output_messages_key="output") on one InMemoryChatMessageHistory.
              What it stores per user turn is HumanMessage(input) and AIMessage(output): the tool rounds of a turn
              live only in the executor's `intermediate_steps` ("agent_scratchpad") and are gone at the next turn.
  delegation  a hand-written tool ask_helper(task) that invokes a helper AgentExecutor on the other backend with an
              empty chat_history and returns its "output" (the documented pattern for this runtime; no built-in)
  switch      a second executor on the other backend behind the same history object; at the switch the stored
              messages go through messages_to_dict() / JSON / messages_from_dict()
`compact` is ignored (no history bounding is configured here).
"""
import json
import os
import uuid

from .common import ASK, MAXC, SYS_C, SYS_P, call, probes

TOPOLOGIES = ("single", "tool", "switch")
BUILTIN_DELEGATION = False          # the helper is exposed with a hand-written tool


def make(topology, P, Cb, stream, compact=False):
    os.environ["LANGCHAIN_TRACING_V2"] = "false"
    os.environ["LANGSMITH_TRACING"] = "false"
    from langchain_classic.agents import AgentExecutor, create_tool_calling_agent
    from langchain_core.chat_history import InMemoryChatMessageHistory
    from langchain_core.messages import SystemMessage, messages_from_dict, messages_to_dict
    from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
    from langchain_core.runnables.history import RunnableWithMessageHistory
    from langchain_core.tools import StructuredTool
    from langchain_openai import ChatOpenAI

    from .drivers import Driver

    def model(b):
        return ChatOpenAI(model=b[1], base_url=b[0] + "/v1", api_key="x", streaming=bool(stream), max_retries=0, timeout=40)

    def tools(agent):
        return [StructuredTool.from_function(f) for f in probes(agent)]

    def executor(b, system, tls):
        prompt = ChatPromptTemplate.from_messages([SystemMessage(content=system), MessagesPlaceholder("chat_history"),
                                                   ("human", "{input}"), MessagesPlaceholder("agent_scratchpad")])
        return AgentExecutor(agent=create_tool_calling_agent(model(b), tls, prompt), tools=tls, max_iterations=MAXC,
                             handle_parsing_errors=False, verbose=False)

    ptools = tools("P")
    if topology == "tool":
        helper = executor(Cb, SYS_C, tools("C"))

        def ask_helper(task: str) -> str:
            """Ask the helper agent to do a task."""
            return helper.invoke({"input": task, "chat_history": []})["output"]      # a fresh helper conversation per delegation
        ptools = ptools + [StructuredTool.from_function(ask_helper, name=ASK)]

    hist = InMemoryChatMessageHistory()

    def session(b):
        return RunnableWithMessageHistory(executor(b, SYS_P, ptools), lambda session_id: hist, input_messages_key="input",
                                          history_messages_key="chat_history", output_messages_key="output")
    lead = session(P)
    lead2 = session(Cb) if topology == "switch" else lead
    cfg = {"configurable": {"session_id": uuid.uuid4().hex}}
    st = {"t": 0}

    def turn(q):
        a = lead if st["t"] == 0 else lead2
        st["t"] += 1
        if topology == "switch" and st["t"] == 2:          # the stored conversation is reloaded and continues on the other backend
            stored = messages_from_dict(json.loads(json.dumps(messages_to_dict(hist.messages))))
            hist.clear()
            hist.add_messages(stored)
        return a.invoke({"input": q}, cfg)["output"]
    return Driver(turn, lambda task: call(ASK, task=task))
