"""smolagents (1.26.0) as a conversation driver: `ToolCallingAgent` on `OpenAIServerModel`.

What is used (public API; the two exceptions are marked):
  * model        OpenAIServerModel(model_id, api_base, api_key, client_kwargs={"max_retries": 0, "timeout": 40}, retry=False).
                 The library sends `tool_choice="required"` and `stop=["Observation:", "Calling tools:"]` with every agent
                 step (models.py:510, agents.py:1295/1311); both are left as they are.
  * system       instructions=SYS_P / SYS_C: "Custom instructions for the agent, will be inserted in the system prompt"
                 (the library's own tool-calling prompt stays around it).
  * tools        @tool functions with the probes' names and parameters (the decorator needs an "Args:" docstring, which
                 the probes do not have, so each probe is wrapped by a function of the same signature).
  * session      agent.run(q, reset=False): the agent's own memory carries the conversation.
  * delegation   managed_agents=[helper], helper built with name="ask_helper": the lead's model sees a tool
                 ask_helper(task: string, additional_args: object, nullable).  The library wraps the task and the helper's
                 answer in its `managed_agent` prompt templates and resets the helper's memory on every call.  Tool calls
                 of one step run in a thread pool (max_tool_threads is left at its default), so two delegations in one
                 step run concurrently on the one helper agent.
  * streaming    stream_outputs=True ("Whether to stream outputs during execution"): model calls go through
                 generate_stream, run() still runs the agent to completion.
  * switch       a second agent on the other backend gets the first one's `memory.steps` (AgentMemory's documented
                 attribute; the step objects are carried over as they are, the library has no loader for a saved memory).
  * budget       max_steps=MAXC.  When the steps are used up the library makes ONE more model call (provide_final_answer,
                 without tools and without the agent's system prompt), so a user turn can cost MAXC + 1 calls.
  * console      logger=AgentLogger(LogLevel.OFF, Console(quiet=True)): with streaming the agent renders every answer
                 on its console whatever the verbosity.  (`logger` is in the constructor's signature, not in its docstring.)
`compact` is ignored.

Plain-text answers.  A ToolCallingAgent has no way to take a model answer without a tool call as the final answer: the
run ends only through the `final_answer` tool ("It is the only way to complete the task, else you will be stuck on a
loop", prompts/toolcalling_agent.yaml).  An answer without a call is a parsing error that is sent back to the model
(agents.py:1327-1331, 597-599) until max_steps is reached.  The conversation scripts end every turn with a plain-text
answer, so with the library as it is no scripted turn can end as scripted.  PLAIN_FINAL (default on; SMOL_PLAIN_FINAL=0
turns it off and gives the library's own behaviour) therefore puts an adapter between server and agent, written as a
subclass of the model class (subclassing Model is the documented extension point; the stream-delta classes it needs
are public names of smolagents.models that are not in its __all__): a COMPLETE, non-blank answer WITHOUT any tool call
is handed to the agent as the call final_answer(answer=<that text>).  It leaves alone, for the library to handle its
own way: answers with tool calls, empty answers, and answers cut by the token limit (finish_reason "length"; only
visible without streaming, the library's stream deltas do not carry a finish reason).
What the adapter adds is the driver's, not the library's: the final_answer call itself, its trace in later prompts
("Calling tools: [... final_answer ...]" / "Observation: <answer>"), and the fact that ANY text the server returns
without a call (also a tool call that the server failed to parse and returned as content) ends the turn instead of
being sent back to the model as an error.
"""
import json
import os
import uuid

from .common import ASK, MAXC, SYS_C, SYS_P, call, probes

TOPOLOGIES = ("single", "tool", "switch")
BUILTIN_DELEGATION = True          # managed_agents=[helper]
PLAIN_FINAL = os.environ.get("SMOL_PLAIN_FINAL", "0") != "0"     # off: scripts end with the final_answer call instead (FINAL_CALL)
FINAL_CALL = ("final_answer", "answer")        # how a model ends a turn in this framework: the harness scripts finals as this call


def make(topology, P, Cb, stream, compact=False):
    from rich.console import Console
    from smolagents import AgentLogger, ChatMessage, LogLevel, OpenAIServerModel, ToolCallingAgent, tool
    from smolagents.models import ChatMessageStreamDelta, ChatMessageToolCallFunction, ChatMessageToolCallStreamDelta

    from .drivers import Driver

    class PlainFinal(OpenAIServerModel):
        """The adapter described in the module docstring."""

        def generate(self, messages, **kw):
            m = super().generate(messages, **kw)
            cut = m.raw.choices[0].finish_reason == "length"
            if kw.get("tools_to_call_from") and not m.tool_calls and (m.content or "").strip() and not cut:
                fa = {"id": str(uuid.uuid4()), "type": "function", "function": {"name": "final_answer", "arguments": {"answer": m.content}}}
                return ChatMessage(role=m.role, content=m.content, tool_calls=[fa], raw=m.raw, token_usage=m.token_usage)
            return m

        def generate_stream(self, messages, **kw):
            text, called = "", False
            for d in super().generate_stream(messages, **kw):
                text, called = text + (d.content or ""), called or bool(d.tool_calls)
                yield d
            if kw.get("tools_to_call_from") and not called and text.strip():
                fn = ChatMessageToolCallFunction(name="final_answer", arguments=json.dumps({"answer": text}))
                yield ChatMessageStreamDelta(tool_calls=[ChatMessageToolCallStreamDelta(index=0, id=str(uuid.uuid4()), type="function", function=fn)])

    def model(b):
        return (PlainFinal if PLAIN_FINAL else OpenAIServerModel)(
            model_id=b[1], api_base=b[0] + "/v1", api_key="x", client_kwargs={"max_retries": 0, "timeout": 40}, retry=False)

    def tools(agent):
        gw, lk, pg = probes(agent)

        @tool
        def get_weather(city: str, unit: str = "c") -> str:
            """Get weather for a city.

            Args:
                city: The city.
                unit: The temperature unit.
            """
            return gw(city, unit)

        @tool
        def lookup(query: str, limit: int = 5, exact: bool = False) -> str:
            """Look something up.

            Args:
                query: The query.
                limit: The maximum number of results.
                exact: Whether to match exactly.
            """
            return lk(query, limit, exact)

        @tool
        def ping() -> str:
            """Ping."""
            return pg()
        return [get_weather, lookup, ping]

    def agent(b, who, **kw):
        quiet = AgentLogger(level=LogLevel.OFF, console=Console(quiet=True))       # streaming renders every answer on the console otherwise
        return ToolCallingAgent(tools=tools(who), model=model(b), instructions=SYS_P if who == "P" else SYS_C, max_steps=MAXC,
                                stream_outputs=stream, logger=quiet, **kw)

    kw = {}
    if topology == "tool":
        kw["managed_agents"] = [agent(Cb, "C", name=ASK, description="Ask the helper agent to do a task.")]
    lead = agent(P, "P", **kw)
    st = {"t": 0, "a": lead}

    def turn(q):
        st["t"] += 1
        if topology == "switch" and st["t"] == 2:          # the same memory continues on the other backend
            st["a"] = agent(Cb, "P")
            st["a"].memory.steps = list(lead.memory.steps)
        out = st["a"].run(q, reset=False)
        return out if out is None else str(out)
    d = Driver(turn, lambda task: call(ASK, task=task))
    d.final_call = None if PLAIN_FINAL else FINAL_CALL
    return d
