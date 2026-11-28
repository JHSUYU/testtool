"""Agno (package `agno`, 3.2.1) as a conversation driver.  Only public API; every agno import is inside make().

  single   Agent(model=OpenAILike, instructions=SYS_P, tools=probes, db=InMemoryDb, session_id, add_history_to_context=True)
  tool     Team(members=[helper Agent on Cb], model=OpenAILike on P, instructions=SYS_P, ...): the leader delegates with the
           library's own tool  delegate_task_to_member(member_id, task);  the member starts from an empty history each time
  switch   one session id in a JsonDb directory; from the second user turn on a NEW Agent on Cb with a NEW JsonDb object
           on the same directory loads the session from disk (SqliteDb needs sqlalchemy, which this venv does not have)

What Agno sends (checked against a recording server): the system message of a plain Agent is exactly `instructions`;
a Team leader's starts with `instructions` and continues with the library's <team> block; a member with a `role` gets
"<your_role>...</your_role>" before its instructions.  History of earlier runs of the session is sent again.

Agent.run() / Team.run() do not raise when the run fails: they return a run output with status ERROR whose content is
the error text (agno/agent/_run.py, `run_response.status = RunStatus.error ... run_response.content = str(e)`).  turn()
reports such a run as an exception, i.e. the way the library reports it, instead of passing the error text off as the
answer of the model.  A streamed run that fails yields a RunErrorEvent as its last item and no run output.
RunOutput.content is the text of all model calls of the run concatenated (models/base.py `model_response.content +=`),
so text written next to a tool call precedes the final answer in what turn() returns.
"""
TOPOLOGIES = ("single", "tool", "switch")
BUILTIN_DELEGATION = True              # Team + delegate_task_to_member are the library's
HELPER_ID = "helper"
DELEGATE = "delegate_task_to_member"


def make(topology, P, Cb, stream, compact=False):
    import os
    import uuid

    os.environ["AGNO_TELEMETRY"] = "false"          # the environment variable overrides telemetry=False (agno/agent/_init.py set_telemetry)
    from agno.agent import Agent
    from agno.models.openai.like import OpenAILike
    from agno.run.agent import RunOutput
    from agno.run.base import RunStatus
    from agno.run.team import TeamRunOutput

    from .common import MAXC, SYS_C, SYS_P, call, probes
    from .drivers import Driver

    def model(b):
        return OpenAILike(id=b[1], base_url=b[0] + "/v1", api_key="x", max_retries=0, timeout=40, retries=0)

    sid = "s" + uuid.uuid4().hex
    # tool_call_limit: "Maximum number of tool calls allowed." (per run; Agno has no limit on model calls per run)
    common = dict(session_id=sid, add_history_to_context=True, tool_call_limit=MAXC, telemetry=False, markdown=False, retries=0)

    if topology == "tool":
        from agno.db.in_memory import InMemoryDb
        from agno.team import Team
        helper = Agent(name="helper", id=HELPER_ID, role="Helper agent.", model=model(Cb), instructions=SYS_C, tools=probes("C"),
                       tool_call_limit=MAXC, telemetry=False, markdown=False, retries=0)
        lead = Team(name="lead", members=[helper], model=model(P), instructions=SYS_P, tools=probes("P"), db=InMemoryDb(), **common)
        agent_for = lambda n: lead  # noqa: E731
    elif topology == "switch":
        import tempfile
        from agno.db.json import JsonDb
        path = tempfile.mkdtemp(prefix="conv_sess_")

        def build(b):
            return Agent(name="lead", model=model(b), instructions=SYS_P, tools=probes("P"), db=JsonDb(db_path=path), **common)
        st = {1: build(P)}

        def agent_for(n):
            if n >= 2 and 2 not in st:
                st[2] = build(Cb)           # new Agent, new db object, other backend: the session is read back from the files
            return st[min(n, 2)]
    else:
        from agno.db.in_memory import InMemoryDb
        lead = Agent(name="lead", model=model(P), instructions=SYS_P, tools=probes("P"), db=InMemoryDb(), **common)
        agent_for = lambda n: lead  # noqa: E731

    n = {"t": 0}

    def turn(q):
        n["t"] += 1
        a = agent_for(n["t"])
        if stream:
            out = None
            for ev in a.run(q, stream=True, yield_run_output=True):     # the run output is the last item of the stream
                out = ev
        else:
            out = a.run(q, stream=False)
        if not isinstance(out, (RunOutput, TeamRunOutput)):             # a failed streamed run ends with a RunErrorEvent, without a run output
            raise RuntimeError(f"agno {type(out).__name__}: {str(getattr(out, 'content', None))[:200]}")
        if out.status != RunStatus.completed:
            raise RuntimeError(f"agno run status {getattr(out.status, 'value', out.status)}: {str(out.content)[:200]}")
        c = out.content                                                 # the text of every model call of the run, concatenated
        return c if isinstance(c, str) or c is None else str(c)

    return Driver(turn, lambda task: call(DELEGATE, member_id=HELPER_ID, task=task))
