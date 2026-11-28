"""Microsoft Agent Framework (agent-framework 1.26.0, `agent_framework`) as a conversation driver.  Only documented
public API; all agent_framework / openai imports are inside make().

  client      agent_framework.openai.OpenAIChatCompletionClient(model=..., async_client=AsyncOpenAI(...)): the Chat
              Completions client of this version ("OpenAIChatClient (Responses API)", "OpenAIChatCompletionClient (Chat
              Completions API)", agent_framework/openai/__init__.py).
  agent       agent_framework.Agent(client=..., instructions=..., tools=[plain functions])   ("instructions ... will be
              put into the messages sent to the chat client service as a system message")
  limit       function_invocation_configuration={"max_iterations": MAXC}   ("Limits the number of LLM roundtrips");
              when it is reached the library asks for one more answer with tool_choice "none", it does not raise.
  session     agent.create_session() -> AgentSession, passed as run(..., session=...).  Without a HistoryProvider and
              without service-side storage "a InMemoryHistoryProvider instance is added to the agent ... stores the
              messages as `state` in the session".
  streaming   agent.run(q, stream=True, session=...) -> ResponseStream; the updates are consumed and
              get_final_response() gives the AgentResponse of the completed run.
  tool        helper.as_tool(name="ask_helper", description=...): the library's own agent-as-tool FunctionTool.  Its
              schema has one required string argument `task` (arg_name default).  The wrapper always runs the helper
              with run(..., stream=True) on a fresh private AgentSession and returns final_response.text.
  switch      AgentSession.to_dict() -> JSON -> AgentSession.from_dict() ("Serialize session to a plain dict for
              storage/transfer"), continued by a second Agent on the other backend.

  answer      AgentResponse.text, the library's text of a run ("Get the concatenated text of all messages"): text that the
              model wrote next to tool calls earlier in the same user turn precedes the final answer in it.

The library reports a model answer cut by the token limit only through AgentResponse.finish_reason ("length" (token
limit)), not through an exception: turn() raises in that case (see `finish()`).  An empty model answer has no signal
at all (text "", finish_reason "stop") and is returned as it is.
The agents are named ("lead", "helper"), as in the library's examples; the library then sends `"name": "lead"` on the
assistant messages it replays from the session (not on those of the running tool loop).
"""
from .common import ASK, MAXC, SYS_C, SYS_P, call, probes

TOPOLOGIES = ("single", "tool", "switch")
BUILTIN_DELEGATION = True           # Agent.as_tool()


def make(topology, P, Cb, stream, compact=False):
    import json

    from agent_framework import Agent, AgentSession
    from agent_framework.openai import OpenAIChatCompletionClient
    from openai import AsyncOpenAI

    from .drivers import Driver, _loop_runner
    run = _loop_runner()

    def client(b):
        cl = AsyncOpenAI(base_url=b[0] + "/v1", api_key="x", max_retries=0, timeout=40)
        return OpenAIChatCompletionClient(model=b[1], async_client=cl, function_invocation_configuration={"max_iterations": MAXC})

    ptools = probes("P")
    if topology == "tool":
        helper = Agent(client=client(Cb), instructions=SYS_C, name="helper", description="Helper agent.", tools=probes("C"))
        ptools = ptools + [helper.as_tool(name=ASK, description="Ask the helper agent to do a task.")]

    def lead(b):
        return Agent(client=client(b), instructions=SYS_P, name="lead", description="Lead agent.", tools=ptools)
    st = {"t": 0, "a": lead(P)}
    st["s"] = st["a"].create_session()

    def finish(r):
        # AgentResponse.finish_reason: '"stop" (natural completion), "length" (token limit), "tool_calls"'.  A run whose
        # last model answer was cut by the token limit is returned like a completed one; the field is the only signal.
        if r.finish_reason == "length":
            raise RuntimeError("agent_framework: the run ended with finish_reason 'length' (answer cut by the token limit)")
        return r.text

    def turn(q):
        st["t"] += 1
        if topology == "switch" and st["t"] == 2:
            # the stored session, serialised and reloaded, continues on the other backend
            st["s"] = AgentSession.from_dict(json.loads(json.dumps(st["s"].to_dict())))
            st["a"] = lead(Cb)

        async def go():
            if stream:
                rs = st["a"].run(q, stream=True, session=st["s"])
                async for _ in rs:
                    pass
                return finish(await rs.get_final_response())
            return finish(await st["a"].run(q, session=st["s"]))
        return run(go())
    return Driver(turn, lambda task: call(ASK, task=task))
