"""Langroid (langroid 0.70.4) as a conversation driver: `ChatAgent` + `Task` on `OpenAIGPTConfig`.  Public API only.

  model       OpenAIGPTConfig(chat_model=<model>, api_base=<base>/v1, api_key="x", stream=<stream>, timeout=40,
              cache_config=None, retry_params=RetryParams(max_retries=0)).  api_base: "used for local or other
              non-OpenAI models".  cache_config=None: no response cache.  retry_params is Langroid's own retry loop; the
              OpenAI SDK client underneath keeps its default max_retries=2 (client_cache.get_openai_client has no such
              parameter), so a failed request is still repeated up to twice by the SDK.
  native      ChatAgentConfig(use_tools=False, use_functions_api=True, use_tools_api=True): "use_functions_api: whether
  tools       to use functions/tools native to the LLM API", "use_tools_api: When `use_functions_api` is True, if this
              is also True, the OpenAI tool-call API is used".  (With use_functions_api=False no `tools` are sent at
              all.)  The other tool defaults are left alone: search_for_tools_everywhere=True (the agent also looks
              for tool JSON in the text of an answer), recognize_string_signals=True (DONE / PASS / SEND_TO in text).
  tools       ToolMessage subclasses (request = tool name, purpose = description, fields = parameters) with a
              `handle()` method that calls the probe function.  On the wire: {"type": "function", "function": {name,
              description, parameters}, "strict": false}; no `request` / `purpose` property, nothing added to the
              system message for them.
  turn        Task(agent, interactive=False, restart=False).run(q, turns=2 * MAXC + 2).  restart=False: "if true
              (default), resets the agent's message history *at every run*", so the session is the agent's own
              message_history.  A turn ends through handle_llm_no_tool=NonToolAction.DONE ("task done": the agent
              answers a tool-less LLM message with an AgentDoneTool carrying its content); without it a
              non-interactive task has no way to end on a plain answer (it stalls and returns None).  One model call
              and the handling of its tool calls are two steps ("One run of step() is considered a turn").
              TaskConfig(enable_loggers=False, enable_html_logging=False): no log files.
  failure     Task.run() does not raise for a run that did not finish: it returns None (status STALLED, MAX_TURNS,
              INF_LOOP: "we don't know ... what the task result should be, so we return None") or a result whose
              metadata.status is not DONE (FIXED_TURNS when `turns` ran out).  turn() raises RuntimeError for both.
  tool        Langroid's own multi-agent mechanism: the helper's Task is a sub-task of the lead's (Task.add_sub_task)
              and the lead's model addresses it with the library's SendTool, enabled for the lead: the native call
              send_tool(to="helper", content=<task>).  The library adds usage guidance and two JSON examples for
              send_tool to the lead's system message.  The helper's answer comes back as the tool result of that
              call.  restart_as_subtask is left at its default (False): the helper keeps its history across
              delegations.  A message with send_tool and any other tool call is answered with "ERROR: Use ONE tool
              at a time!" for every call (agent/base.py `_get_multiple_orch_tool_errs`).
  switch      a second agent on the other backend gets the first one's history through
              ChatAgent.export_history() -> JSON -> ChatAgent.import_history(); a new Task(restart=False) runs it.
  console     settings.quiet = True ("quiet mode (i.e. suppress all output)"; process-wide).
`compact` is ignored.

GC (default on, LANGROID_GC=0 turns it off): gc.collect() before every user turn.  It is the driver's, not the
library's, and touches nothing on the wire.  When a streamed answer fails inside the library (see below) the abandoned
`openai.Stream` stays alive in a reference cycle; when the collector later finalises it during a request, closing its
connection needs the httpcore pool lock the request already holds and the thread deadlocks (until the runner's alarm,
whose TimeoutError is swallowed inside the finaliser).  Collecting between turns closes such streams at a safe point.

Seen with this version: with stream=True, a streamed tool call whose first delta has a name and no `arguments` (what
the vLLM tool parsers of most backends here send) raises TypeError in OpenAIGPT.tool_deltas_to_tools
(language_models/openai_gpt.py:2228); the library echoes tool-call arguments back with an added "request": <tool name>
(agent/base.py:1683 updates the parsed arguments in place); user messages carry "name": <agent name>.
"""
import os

from .common import MAXC, SYS_C, SYS_P, call, probes

TOPOLOGIES = ("single", "tool", "switch")
BUILTIN_DELEGATION = True           # Task.add_sub_task(helper task) + the library's SendTool
HELPER = "helper"                   # name of the helper's task: the `to` argument of send_tool
GC = os.environ.get("LANGROID_GC", "1") != "0"


def make(topology, P, Cb, stream, compact=False):
    import gc

    import langroid as lr
    from langroid.agent.tools.orchestration import SendTool
    from langroid.language_models.base import RetryParams
    from langroid.language_models.openai_gpt import OpenAIGPTConfig
    from langroid.mytypes import NonToolAction
    from langroid.utils.configuration import settings

    from .drivers import Driver
    settings.quiet = True

    def llm(b):
        return OpenAIGPTConfig(chat_model=b[1], api_base=b[0] + "/v1", api_key="x", stream=bool(stream), timeout=40,
                               cache_config=None, retry_params=RetryParams(max_retries=0))

    def tools(who):
        gw, lk, pg = probes(who)

        class GetWeather(lr.ToolMessage):
            request: str = "get_weather"
            purpose: str = "Get weather for a city."
            city: str
            unit: str = "c"

            def handle(self) -> str:
                return gw(self.city, self.unit)

        class Lookup(lr.ToolMessage):
            request: str = "lookup"
            purpose: str = "Look something up."
            query: str
            limit: int = 5
            exact: bool = False

            def handle(self) -> str:
                return lk(self.query, self.limit, self.exact)

        class Ping(lr.ToolMessage):
            request: str = "ping"
            purpose: str = "Ping."

            def handle(self) -> str:
                return pg()
        return [GetWeather, Lookup, Ping]

    def agent(b, who, name):
        a = lr.ChatAgent(lr.ChatAgentConfig(
            name=name, llm=llm(b), system_message=SYS_P if who == "P" else SYS_C, vecdb=None, show_stats=False,
            use_tools=False, use_functions_api=True, use_tools_api=True,
            handle_llm_no_tool=NonToolAction.DONE))
        a.enable_message(tools(who), use=True, handle=True)
        return a

    def task(a, name):
        return lr.Task(a, name=name, interactive=False, restart=False,
                       config=lr.TaskConfig(enable_loggers=False, enable_html_logging=False))

    lead = agent(P, "P", "lead")
    lead_task = task(lead, "lead")
    if topology == "tool":
        lead.enable_message(SendTool, use=True, handle=True)
        lead_task.add_sub_task(task(agent(Cb, "C", HELPER), HELPER))
    st = {"t": 0, "a": lead, "task": lead_task}

    def turn(q):
        st["t"] += 1
        if GC:
            gc.collect()
        if topology == "switch" and st["t"] == 2:          # the exported history, reloaded, continues on the other backend
            a2 = agent(Cb, "P", "lead")
            a2.import_history(st["a"].export_history())
            st["a"], st["task"] = a2, task(a2, "lead")
        r = st["task"].run(q, turns=2 * MAXC + 2)
        if r is None:
            raise RuntimeError("langroid: Task.run() returned None (the task stalled or hit a limit: no result)")
        if r.metadata.status != lr.StatusCode.DONE:
            raise RuntimeError(f"langroid: Task.run() ended with status {r.metadata.status}, not DONE")
        return r.content
    return Driver(turn, lambda t: call(SendTool.default_value("request"), to=HELPER, content=t))
