"""CrewAI (crewai 1.15.45) as a conversation driver: standalone `Agent.kickoff()` with native tool calling.

What is used (public API; line numbers are in site-packages/crewai):
  * model        LLM(model="openai/<name>", base_url=..., api_key="x", timeout=40, max_retries=0, stream=...).  The "openai/"
                 prefix with a base_url routes to the native provider (OpenAICompletion, api="completions", custom_openai),
                 not to LiteLLM.  Its supports_function_calling() is True, and with at least one tool the executor then
                 takes the native path by itself (agent/core.py:698, agents/agent_executor.py:1613): the tools go in the
                 chat-completions `tools` parameter (tool_choice "auto"), there is no ReAct text in the prompt, and a
                 plain-text answer without a call IS the final answer (agent_executor.py:1793) -- no "Final Answer:"
                 convention and no final tool call, so no `final_call`.  Nothing has to be selected.
  * system       role / goal / backstory.  The system message on the wire is
                 "You are <role>. <backstory>\\nYour personal goal is: <goal>" with SYS_P / SYS_C as the backstory; the user
                 turn is sent as "\\nCurrent Task: <text>" (translations/en.json: role_playing, native_task).
  * tools        crewai.tools.tool(f) on the probe functions.  Wire names are unchanged (get_weather, lookup, ping), so no
                 tool_alias.  The library sends every schema with "strict": true, additionalProperties false and ALL
                 parameters in "required"; the defaults are not on the wire (utilities/agent_utils.py:248) but still apply
                 when the model leaves an argument out.
  * session      Agent.kickoff(messages) is stateless ("The last ``user`` message is the request the agent answers; every
                 other message keeps its role and its place around it").  The driver keeps the list itself: after a turn it
                 stores LiteAgentOutput.messages without the system message (user turns as the library formatted them,
                 assistant tool calls, tool results, final answer) and passes it back with the new user message appended.
                 A turn that raises leaves the stored list as it was.  (Agent(conversational=True).handle_turn() is the
                 library's own session, marked experimental; it keeps only the user text and the final answers.)
  * delegation   lead.get_delegation_tools([helper]): the two tools a Crew injects for an agent with allow_delegation=True
                 (crew.py:1784), handed to the lead as ordinary tools.  allow_delegation itself is only read by Crew; under
                 Agent.kickoff() it adds nothing, and a Crew has no session across kickoffs.  On the wire:
                 delegate_work_to_coworker(task, context, coworker) and ask_question_to_coworker(question, context,
                 coworker), all arguments required.  The helper is run with execute_task() on a new Task and receives
                 "\\nCurrent Task: <task>\\n\\nThis is the expected criteria for your final answer: Your best answer to your
                 coworker asking you this, accounting for the context shared.\\nyou MUST return the actual complete content
                 as the final answer, not a summary."  (plus "This is the context you're working with:" when context is not
                 empty); its answer text is the tool result.  Every delegation is a fresh helper conversation.
  * switch       a second Agent on the other backend gets the stored message list after a JSON round trip.
  * streaming    LLM(stream=True): requests carry stream=true and stream_options.include_usage; kickoff() still runs to
                 completion.
  * budget       max_iter=MAXC.  When it is used up the library appends a user message ("Now it's time you MUST give your
                 absolute best final answer...") and makes ONE more model call, so a turn can cost MAXC + 1 calls.
  * console      verbose=False does not silence a standalone agent (the global formatter is created verbose and only Crew
                 resets it, events/event_listener.py:172, crew.py:660); the turn runs in a context with
                 set_suppress_console_output(True), which is what Agent.handle_turn() does.
Left at the library's defaults: respect_context_window=True (history is summarised by extra model calls once it exceeds the
assumed window, 8192 tokens for an unknown model), max_retry_limit=2, tool failure policy "warn", tool cache.
LiteAgentOutput has no status for a failed or incomplete run (`tool_failures` lists tools that failed inside a completed
run), so there is nothing for the driver to turn into an exception; `compact` is ignored.
"""
import os

from .common import MAXC, SYS_C, SYS_P, call, probes

TOPOLOGIES = ("single", "tool", "switch")
BUILTIN_DELEGATION = True          # the library's DelegateWorkTool / AskQuestionTool (Agent.get_delegation_tools)
DELEGATE = "delegate_work_to_coworker"      # wire name of the tool "Delegate work to coworker"
HELPER = "helper"


def make(topology, P, Cb, stream, compact=False):
    os.environ["CREWAI_DISABLE_TELEMETRY"] = "true"
    os.environ["OTEL_SDK_DISABLED"] = "true"
    os.environ["CREWAI_TRACING_ENABLED"] = "false"
    import contextvars
    import json

    from crewai import LLM, Agent
    from crewai.events.utils.console_formatter import set_suppress_console_output
    from crewai.tools import tool

    from .drivers import Driver

    def agent(b, who):
        llm = LLM(model="openai/" + b[1], base_url=b[0] + "/v1", api_key="x", timeout=40, max_retries=0, stream=bool(stream))
        return Agent(role="lead" if who == "P" else HELPER, goal="Answer the user.", backstory=SYS_P if who == "P" else SYS_C,
                     llm=llm, tools=[tool(f) for f in probes(who)], max_iter=MAXC, verbose=False)

    lead = agent(P, "P")
    if topology == "tool":
        lead.tools = list(lead.tools) + lead.get_delegation_tools([agent(Cb, "C")])
    st = {"t": 0, "a": lead, "m": []}

    def turn(q):
        st["t"] += 1
        if topology == "switch" and st["t"] == 2:          # the stored conversation, reloaded, continues on the other backend
            st["m"] = json.loads(json.dumps(st["m"]))
            st["a"] = agent(Cb, "P")
        ctx = contextvars.copy_context()
        ctx.run(set_suppress_console_output, True)
        out = ctx.run(st["a"].kickoff, st["m"] + [{"role": "user", "content": q}])
        st["m"] = [m for m in out.messages if m.get("role") != "system"]
        return out.raw
    return Driver(turn, lambda task: call(DELEGATE, task=task, context="", coworker=HELPER))
