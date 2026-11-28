"""Google ADK (google-adk) as a conversation driver.

LlmAgent + LiteLlm (LiteLLM's OpenAI-compatible route -> plain Chat Completions on the local server), run by a Runner
on an InMemorySessionService.  Only documented public API; all google.adk / litellm imports are inside make().

  single   one LlmAgent, one session
  tool     the helper LlmAgent (backend Cb) is given to the lead as AgentTool(agent=helper): ADK's own agent-as-tool.
           The tool's name is the helper agent's name and its only argument is `request`.
  switch   one session; from the second user turn on a second LlmAgent / Runner on the other backend continues the
           same (app name, user id, session id) of the same session service: the history is read back from the store.
"""
import uuid

from .common import ASK, MAXC, SYS_C, SYS_P, call, probes

TOPOLOGIES = ("single", "tool", "switch")
BUILTIN_DELEGATION = True           # topology "tool" uses google.adk.tools.agent_tool.AgentTool
APP, USER = "conv", "u"


def make(topology, P, Cb, stream, compact=False):
    from google.adk.agents import LlmAgent
    from google.adk.agents.run_config import RunConfig, StreamingMode
    from google.adk.models.lite_llm import LiteLlm
    from google.adk.runners import Runner
    from google.adk.sessions import InMemorySessionService
    from google.adk.tools.agent_tool import AgentTool
    from google.genai import types

    from .drivers import Driver, _loop_runner
    run = _loop_runner()

    def model(b):
        # "openai/<model>" + api_base: LiteLLM's OpenAI-compatible route (POST <api_base>/chat/completions)
        return LiteLlm(model="openai/" + b[1], api_base=b[0] + "/v1", api_key="x", num_retries=0, timeout=40)

    ptools = probes("P")
    if topology == "tool":
        helper = LlmAgent(name=ASK, model=model(Cb), instruction=SYS_C, description="Ask the helper agent to do a task.", tools=probes("C"))
        ptools = ptools + [AgentTool(agent=helper)]

    def lead(b):
        return LlmAgent(name="lead", model=model(b), instruction=SYS_P, description="Lead agent.", tools=ptools)
    sessions = InMemorySessionService()
    sid = "s" + uuid.uuid4().hex
    runner = Runner(app_name=APP, agent=lead(P), session_service=sessions)
    runner2 = Runner(app_name=APP, agent=lead(Cb), session_service=sessions) if topology == "switch" else runner
    cfg = RunConfig(streaming_mode=StreamingMode.SSE if stream else StreamingMode.NONE, max_llm_calls=MAXC)
    st = {"t": 0}

    def turn(q):
        async def go():
            if st["t"] == 0:
                await sessions.create_session(app_name=APP, user_id=USER, session_id=sid)
            r = runner if st["t"] == 0 else runner2
            st["t"] += 1
            last = None
            msg = types.Content(role="user", parts=[types.Part(text=q)])
            async for ev in r.run_async(user_id=USER, session_id=sid, new_message=msg, run_config=cfg):
                if ev.is_final_response():          # "a complete, user-facing response"; streamed chunks are partial
                    last = ev
            if last is None:
                return None
            if last.error_code:
                # ADK does not raise when the model's answer is cut by the token limit, is empty or is a call whose
                # arguments do not parse: it ends the run with an event that carries error_code / error_message
                # ("Error code if the response is an error").  The driver reports that event as the turn's failure.
                raise RuntimeError(f"ADK error event: {getattr(last.error_code, 'name', last.error_code)}: {last.error_message}")
            parts = last.content.parts if last.content and last.content.parts else []
            return "".join(p.text for p in parts if p.text and not p.thought)
        return run(go())
    return Driver(turn, lambda task: call(ASK, request=task))
