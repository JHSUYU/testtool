"""AgentScope (agentscope 2.0.7.post1) as a conversation driver.  Only documented public API.

AgentScope 2.x has no `ReActAgent`, no separate memory / formatter arguments on the agent and no `state_dict()` /
`load_state_dict()`: the 1.x ReActAgent is `agentscope.agent.Agent` (a reasoning-acting loop configured by `ReActConfig`),
its memory is `AgentState.context` (a pydantic model, in process), and the formatter belongs to the model.

  model     OpenAIChatModel(credential=OpenAICredential(api_key="x", base_url=base + "/v1"), model=..., stream=...,
            formatter=OpenAIChatFormatter(), client_kwargs={"max_retries": 0, "timeout": 40}, max_retries=MODEL_RETRIES)
            -> Chat Completions.  The model has a retry loop of its own on top of the OpenAI client's ("max_retries: The
            maximum number of retries for the OpenAI API", default 3, for connection / timeout / rate-limit / 5xx errors);
            it is switched off like the client's, so that one scripted model call is one request.
  agent     Agent(name, system_prompt, model, toolkit, state, react_config=ReActConfig(max_iters=MAXC)).  A reply ends
            with the first model answer that has no tool call and is not thinking only (plain text ends the turn: no
            finish tool, so no `final_call`).  After MAXC rounds the agent makes one more request with a hint and
            tool_choice "none" and ends the reply with finished_reason "exceed_max_iters".
  tools     the probe functions as FunctionTool(f) in a Toolkit: name, description and JSON schema come from the function
            (names on the wire stay get_weather / lookup / ping, so no `tool_alias`); a str return value is wrapped by the
            adapter.  FunctionTool asks for user confirmation by default ("Custom function tools must be explicitly allowed
            by the user"), so each registered tool gets a tool-name-level allow rule in the state's PermissionContext
            (PermissionRule(tool_name=..., rule_content=None, behavior=ALLOW)), the documented way to allow one.
  session   one AgentState per conversation; Agent.reply(UserMsg) appends to state.context.
  tool      this version has no agent-as-tool in the library (the team tools under agentscope.app need the FastAPI service),
            so `ask_helper(task: str)` is a hand-written async tool function after the 1.x documentation's pattern: it
            builds a fresh helper Agent (backend Cb), awaits its reply to the task and returns the reply's text.
  switch    from the second user turn on a second Agent on backend Cb continues the conversation: the first agent's
            AgentState ("The agent state that should be saved and loaded from storage") goes through model_dump_json() ->
            AgentState.model_validate_json() and is passed as state= (2.x's replacement of state_dict/load_state_dict).

AgentScope does not raise when a reply does not complete: the returned Msg carries `finished_reason`
(ReplyFinishedReason: completed / interrupted / exceed_max_iters / error; None when the reply is parked on a tool call that
waits for confirmation).  `run` below reports everything but "completed" as the turn's (or the helper's) failure.
Left at the library's defaults: runtime-state injection (InjectionConfig.inject_runtime_state=True appends a
<system-reminder> with the current time to the context before the first model call, sent as a `user` message) and
context compression (never triggered here: context_size 128000).
"""
from .common import ASK, MAXC, SYS_C, SYS_P, call, probes

TOPOLOGIES = ("single", "tool", "switch")
BUILTIN_DELEGATION = False          # topology "tool": a hand-written tool function that runs the helper agent
MODEL_RETRIES = 0                   # OpenAIChatModel's own retry loop (library default: 3)


def make(topology, P, Cb, stream, compact=False):
    import agentscope
    from agentscope.agent import Agent, ReActConfig
    from agentscope.credential import OpenAICredential
    from agentscope.formatter import OpenAIChatFormatter
    from agentscope.message import UserMsg
    from agentscope.model import OpenAIChatModel
    from agentscope.permission import PermissionBehavior, PermissionContext, PermissionRule
    from agentscope.state import AgentState
    from agentscope.tool import FunctionTool, Toolkit
    from agentscope.types import ReplyFinishedReason

    from .drivers import Driver, _loop_runner
    agentscope.setup_logger("CRITICAL")         # the library logs to the console (INFO) by default; nothing else prints
    run_loop = _loop_runner()

    def model(b):
        return OpenAIChatModel(credential=OpenAICredential(api_key="x", base_url=b[0] + "/v1"), model=b[1], stream=bool(stream),
                               formatter=OpenAIChatFormatter(), client_kwargs={"max_retries": 0, "timeout": 40},
                               max_retries=MODEL_RETRIES)

    def allowed(tools):
        """A new agent state in which exactly these tools may run without asking the user."""
        rules = {t.name: [PermissionRule(tool_name=t.name, rule_content=None, behavior=PermissionBehavior.ALLOW, source="session")]
                 for t in tools}
        return AgentState(permission_context=PermissionContext(allow_rules=rules))

    def agent(name, system, b, tools, state=None):
        return Agent(name=name, system_prompt=system, model=model(b), toolkit=Toolkit(tools=tools),
                     state=state if state is not None else allowed(tools), react_config=ReActConfig(max_iters=MAXC))

    async def run(a, text):
        msg = await a.reply(UserMsg(name="user", content=text))
        if msg.finished_reason != ReplyFinishedReason.COMPLETED:
            # the library's only sign of a reply that did not complete (iteration limit, interruption, parked tool call)
            reason = getattr(msg.finished_reason, "value", msg.finished_reason)
            raise RuntimeError(f"AgentScope reply did not complete: finished_reason={reason}: {msg.get_text_content() or ''}")
        return msg.get_text_content() or ""

    def tools(who):
        return [FunctionTool(f) for f in probes(who)]
    ptools = tools("P")
    if topology == "tool":
        async def ask_helper(task: str) -> str:
            """Ask the helper agent to do a task."""
            return await run(agent("helper", SYS_C, Cb, tools("C")), task)       # a fresh helper conversation per delegation
        ptools = ptools + [FunctionTool(ask_helper, name=ASK)]
    st = {"t": 0, "a": agent("lead", SYS_P, P, ptools)}

    def turn(q):
        st["t"] += 1
        if topology == "switch" and st["t"] == 2:
            # the stored agent state, serialised and reloaded, continues on the other backend
            saved = st["a"].state.model_dump_json()
            st["a"] = agent("lead", SYS_P, Cb, tools("P"), state=AgentState.model_validate_json(saved))
        return run_loop(run(st["a"], q))
    return Driver(turn, lambda task: call(ASK, task=task))
