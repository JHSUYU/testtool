"""Haystack (haystack-ai 3.5.0) as a conversation driver: `haystack.components.agents.Agent` on OpenAIChatGenerator.

Only public API, used the way the docstrings show it:
  * tools        create_tool_from_function(f)  (name, description and schema come from the function)
  * session      Agent is stateless between runs; the next user turn is run on the `messages` the previous run returned
                 plus the new user message.  The Agent prepends its `system_prompt` on every run, and the returned
                 `messages` contain it, so it is taken off before the list is passed back.
  * delegation   haystack.tools.AgentTool(agent=helper, name="ask_helper", ...): the library's agent-as-tool
                 (a ComponentTool subclass).  With its defaults the lead's model passes
                 {"messages": [{"role": "user", "content": <task>}]} and gets the text of the helper's last message.
  * streaming    streaming_callback on the chat generator (a no-op callback makes every request a streaming one)
  * switch       a second Agent on the other backend continues on the same message list, which is passed through
                 ChatMessage.to_dict() / JSON / ChatMessage.from_dict() at the switch
`compact` is ignored (no history bounding is configured here).
"""
import json
import os

from .common import ASK, MAXC, SYS_C, SYS_P, call, probes

TOPOLOGIES = ("single", "tool", "switch")
BUILTIN_DELEGATION = True          # haystack.tools.AgentTool


def make(topology, P, Cb, stream, compact=False):
    os.environ["HAYSTACK_TELEMETRY_ENABLED"] = "False"
    from haystack.components.agents import Agent
    from haystack.components.generators.chat import OpenAIChatGenerator
    from haystack.dataclasses import ChatMessage, ChatRole
    from haystack.tools import AgentTool, create_tool_from_function
    from haystack.utils import Secret

    from .drivers import Driver

    def on_chunk(chunk):               # consuming the stream is all that is needed
        pass

    def gen(b):
        return OpenAIChatGenerator(api_key=Secret.from_token("x"), model=b[1], api_base_url=b[0] + "/v1", timeout=40, max_retries=0,
                                   streaming_callback=on_chunk if stream else None)

    def tools(agent):
        return [create_tool_from_function(f) for f in probes(agent)]

    ptools = tools("P")
    if topology == "tool":
        helper = Agent(chat_generator=gen(Cb), tools=tools("C"), system_prompt=SYS_C, max_agent_steps=MAXC)
        ptools.append(AgentTool(agent=helper, name=ASK, description="Ask the helper agent to do a task."))
    lead = Agent(chat_generator=gen(P), tools=ptools, system_prompt=SYS_P, max_agent_steps=MAXC)
    lead2 = Agent(chat_generator=gen(Cb), tools=ptools, system_prompt=SYS_P, max_agent_steps=MAXC) if topology == "switch" else lead
    st = {"t": 0, "hist": []}

    def turn(q):
        a = lead if st["t"] == 0 else lead2
        st["t"] += 1
        if topology == "switch" and st["t"] == 2:          # the stored conversation is reloaded and continues on the other backend
            st["hist"] = [ChatMessage.from_dict(d) for d in json.loads(json.dumps([m.to_dict() for m in st["hist"]]))]
        r = a.run(messages=st["hist"] + [ChatMessage.from_user(q)])
        st["hist"] = [m for m in r["messages"] if not m.is_from(ChatRole.SYSTEM)]
        return r["last_message"].text

    def deleg(task):
        return call(ASK, messages=[{"role": "user", "content": task}])
    return Driver(turn, deleg)
