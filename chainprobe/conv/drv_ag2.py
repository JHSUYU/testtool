"""AG2 (ag2 1.3.4, `import ag2`: the 1.x protocol-driven API, not the classic `autogen` namespace) as a conversation
driver.  Only documented public API; all ag2 imports are inside make().

  model       ag2.config.OpenAICompletionsConfig(model=..., base_url=..., api_key=..., max_retries=..., timeout=...,
              streaming=...)   ("Configure the OpenAI Chat Completions API, including compatible endpoints.",
              ag2/config/openai/config.py; README: "pass a key explicitly with OpenAICompletionsConfig(model=..., api_key=...)")
  agent       ag2.Agent(name, prompt=..., config=..., tools=[...])   (README "Run your first agent"); the prompt is sent
              as the system message.
  tools       the probe functions wrapped with ag2.tool   (README "Tools": "Plain Python functions, decorated with
              `@tool`"); the wire names and parameters are those of the functions.
  session     README "Agents": "`ask()` runs a turn; calling `ask()` on the returned reply continues the *same*
              conversation, preserving its history."  The first turn is `agent.ask(q, stream=MemoryStream())`, every
              later one `reply.ask(q)` on the last AgentReply.  While no reply exists (the first turn raised), the next
              turn is `agent.ask(q, stream=<the same stream>)`, which continues on that stream's history.
  streaming   OpenAICompletionsConfig(streaming=True): `ask()` still runs the whole tool loop and returns the AgentReply
              (the library then also sends stream_options={"include_usage": true}).
  limit       none.  The 1.x Agent has no documented bound on model calls / tool rounds per `ask()` (the loop in
              ag2/agent.py `_execute_turn` is `while True`), so MAXC is not applied.
  tool        helper.as_tool(name="ask_helper", description=...)   ("Expose this agent as a delegation tool for another
              agent."; stream=None: "each delegation runs on a fresh `MemoryStream`").  The tool's schema is
              {objective: string (required), context: string = ""}; the helper is asked `objective` (plus a
              "## Context" section when `context` is not empty) and the tool returns the helper's reply text.
  switch      the stored history (`stream.history.get_events()`) is serialised with BaseEvent.to_dict() ("Serialize this
              event to a JSON-compatible dictionary"), sent through JSON, rebuilt with <event class>.from_dict()
              ("Reconstruct an event from a serialized dictionary") and written to a new MemoryStream with
              History.replace(); a second Agent on the other backend continues with `ask(q, stream=<new stream>)`.

  answer      AgentReply.body ("Text body of the model's response for this turn"): the text of the last model response
              only; None when that response had no text.

The library does not raise when the model's last answer was cut by the token limit: the turn ends like a completed one
and the only signal is AgentReply.response.finish_reason (ModelResponse.finish_reason, "Tracing information" in
ag2/events/types.py).  turn() raises in that case (see `finish()`).  An empty model answer has no signal at all
(body None, finish_reason "stop") and is returned as it is.
No telemetry is switched off because none is on: tracing / metrics are opt-in middleware (TelemetryMiddleware,
MetricsMiddleware) that this driver does not register.
"""
from .common import ASK, SYS_C, SYS_P, call, probes

TOPOLOGIES = ("single", "tool", "switch")
BUILTIN_DELEGATION = True           # Agent.as_tool()


def make(topology, P, Cb, stream, compact=False):
    import json

    import ag2.events as events
    from ag2 import Agent, MemoryStream, tool
    from ag2.config import OpenAICompletionsConfig

    from .drivers import Driver, _loop_runner
    run = _loop_runner()

    def config(b):
        return OpenAICompletionsConfig(model=b[1], base_url=b[0] + "/v1", api_key="x", max_retries=0, timeout=40, streaming=bool(stream))

    def tools(agent):
        return [tool(f) for f in probes(agent)]

    def lead(b):
        t = tools("P")
        if topology == "tool":
            helper = Agent("helper", prompt=SYS_C, config=config(Cb), tools=tools("C"))
            t = t + [helper.as_tool(name=ASK, description="Ask the helper agent to do a task.")]
        return Agent("lead", prompt=SYS_P, config=config(b), tools=t)
    st = {"t": 0, "a": lead(P), "s": MemoryStream(), "r": None}

    def finish(reply):
        # ModelResponse.finish_reason is the provider's finish reason of the last model call.  A turn whose last answer
        # was cut by the token limit is returned like a completed one; the field is the only signal.
        if reply.response.finish_reason == "length":
            raise RuntimeError("ag2: the turn ended with finish_reason 'length' (answer cut by the token limit)")
        return reply.body

    def turn(q):
        st["t"] += 1

        async def go():
            if topology == "switch" and st["t"] == 2:
                # the stored conversation, serialised and reloaded, continues with a second agent on the other backend
                saved = json.dumps([[type(e).__name__, e.to_dict()] for e in await st["s"].history.get_events()])
                st["a"], st["s"], st["r"] = lead(Cb), MemoryStream(), None
                await st["s"].history.replace([getattr(events, n).from_dict(d) for n, d in json.loads(saved)])
            if st["r"] is None:
                reply = await st["a"].ask(q, stream=st["s"])
            else:
                reply = await st["r"].ask(q)
            st["r"] = reply
            return finish(reply)
        return run(go())
    return Driver(turn, lambda task: call(ASK, objective=task))
