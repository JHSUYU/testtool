"""Strands Agents (strands-agents 1.66.0) as a conversation driver.  Only documented public API.

  model       strands.models.openai.OpenAIModel(client_args=..., model_id=..., stream=...)   ("stream: Whether to use
              OpenAI chat completion streaming. Defaults to True.")
  tools       the probe functions wrapped with @strands.tool
  session     the Agent's own message history (agent.messages), one Agent object per conversation
  limit       invoke_async(..., limits={"turns": MAXC})   (Limits.turns: "One turn is one model call plus any tool
              execution that follows"; reaching it ends the run with stop_reason "limit_turns", no exception)
  tool        Agent.as_tool(name=..., description=...): the library's own agent-as-tool adapter.  Its schema has one
              string argument `input`; preserve_context=False (the default) resets the helper before every call, so
              each delegation is a fresh helper conversation.
  switch      Agent.take_snapshot(preset="session") -> Snapshot.to_dict() -> JSON -> Snapshot.from_dict() ->
              Agent.load_snapshot() on a second Agent that runs on the other backend.
"""
from .common import ASK, MAXC, SYS_C, SYS_P, call, probes

TOPOLOGIES = ("single", "tool", "switch")
BUILTIN_DELEGATION = True           # Agent.as_tool()


def make(topology, P, Cb, stream, compact=False):
    import asyncio
    import json

    from strands import Agent, Snapshot, tool
    from strands.models.openai import OpenAIModel

    from .drivers import Driver
    loop = asyncio.new_event_loop()

    def model(b):
        return OpenAIModel(client_args={"base_url": b[0] + "/v1", "api_key": "x", "max_retries": 0, "timeout": 40},
                           model_id=b[1], stream=bool(stream))

    def tools(agent):
        return [tool(f) for f in probes(agent)]
    ptools = tools("P")
    if topology == "tool":
        helper = Agent(model=model(Cb), system_prompt=SYS_C, tools=tools("C"), callback_handler=None, name="helper",
                       description="Helper agent.")
        ptools = ptools + [helper.as_tool(name=ASK, description="Ask the helper agent to do a task.")]
    lead = Agent(model=model(P), system_prompt=SYS_P, tools=ptools, callback_handler=None, name="lead")
    st = {"t": 0, "a": lead}

    def turn(q):
        st["t"] += 1
        if topology == "switch" and st["t"] == 2:
            # the stored session, serialised and reloaded, continues on the other backend
            snap = json.loads(json.dumps(st["a"].take_snapshot(preset="session").to_dict()))
            st["a"] = Agent(model=model(Cb), system_prompt=SYS_P, tools=tools("P"), callback_handler=None, name="lead")
            st["a"].load_snapshot(Snapshot.from_dict(snap))
        return str(loop.run_until_complete(st["a"].invoke_async(q, limits={"turns": MAXC})))
    return Driver(turn, lambda task: call(ASK, input=task))
