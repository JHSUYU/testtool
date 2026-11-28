"""PraisonAI Agents (package `praisonaiagents`, 1.8.2) as a conversation driver.  Only documented public API; every
framework import is inside make().

REQUIRES the library's [llm] extra (litellm).  base_url=, a model dict and a "provider/model" name all select the
library's LiteLLM backend (praisonaiagents/llm/llm.py; agent/agent.py `resolve_agent_llm_init_params`), and the served
model names here all contain "/".  The other backend (plain OpenAI client) only takes a name without "/" and one
process-wide OPENAI_BASE_URL, so it cannot address these servers.  make() raises when litellm is not importable.

  model      Agent(model={"model": "openai/<served name>", "timeout": 40}, base_url=<base>/v1, api_key="x", retry=False)
             ("base_url: Custom LLM endpoint URL"; README: "`provider/model` names are routed through litellm").
             "openai/" is litellm's prefix for an OpenAI-compatible server; the served name reaches the wire unchanged.
             Not default: timeout 40 (default 600 s, llm.py `_DEFAULT_LLM_TIMEOUT_S`) and retry=False (default: 3
             retries inside LLM, llm.py `self._max_retries = extra_settings.get('max_retries', 3)`).
             Defaults kept: output "silent" (verbose/markdown/stream off), reflection off, loop guard, output
             continuation, handoff tool policy.
  prompt     instructions=SYS_x ("Direct instructions (overrides role/goal/backstory)").  The system message on the wire
             starts with SYS_x and continues with library text: "Your Role: Assistant", "You have access to the
             following tools: ...", "Explain Before Acting: ...", "## Security: ..." (agent/chat_mixin.py).
  tools      the probe functions as they are; names, parameters and required lists reach the server unchanged in the
             chat-completions `tools` parameter.  Tool results are sent JSON-encoded (a str result arrives in quotes).
  session    the Agent's own chat_history, one Agent per conversation; turn() is agent.chat(q).  chat_history keeps the
             user text and the final assistant text only (chat_mixin.py `_commit_assistant_reply`): tool calls and tool
             results of earlier user turns are not sent again.
  tool       helper.as_tool(description, tool_name="ask_helper"): the library's agent-as-tool adapter (a Handoff with
             ContextPolicy.NONE, agent/execution_mixin.py).  Schema: one required string `task`; the helper gets the
             task as its user message and starts from an empty history on every call; the lead's model sees
             "Handoff successful. helper response: <text>" (agent/handoff.py).
  switch     second Agent on the other backend; lead2.chat_history = json.loads(json.dumps(lead.chat_history))
             (chat_history is a public property with a setter)
  stream     output=OutputConfig(stream=True) ("streaming moved into output="); chat() still returns the full text

chat() does not raise when the model call fails: it returns None, emits a FutureWarning and keeps the exception on
agent._last_error (agent/chat_mixin.py `_none_after_failed_turn`: "chat()/achat()/start() return None when the LLM call
fails ... Raising instead is a 2.0 decision").  turn() raises in that case.

make() sets process-wide environment switches so that nothing leaves the machine: the library's telemetry opt-outs,
litellm's bundled price table, and HF_HUB_OFFLINE (see the comment there).
"""
from .common import ASK, SYS_C, SYS_P, call, probes

TOPOLOGIES = ("single", "tool", "switch")
BUILTIN_DELEGATION = True           # Agent.as_tool()


def make(topology, P, Cb, stream, compact=False):
    import importlib.util
    import json
    import os

    # opt-outs the library documents (praisonaiagents/telemetry/__init__.py, _config.py); set before the first import
    os.environ["PRAISONAI_TELEMETRY_DISABLED"] = "true"
    os.environ["DO_NOT_TRACK"] = "true"
    os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"     # litellm: use the bundled price table, do not fetch it
    # litellm's cost calculator counts tokens with a Hugging Face tokenizer when the model name contains "llama-3"
    # (litellm/utils.py _select_tokenizer_helper) and asks huggingface.co for it; keep huggingface_hub off the network
    os.environ["HF_HUB_OFFLINE"] = "1"
    if importlib.util.find_spec("litellm") is None:
        raise RuntimeError('praisonaiagents needs its [llm] extra (litellm) for base_url= / "provider/model" models; '
                           "it is not installed in this interpreter")
    from praisonaiagents import Agent

    from .drivers import Driver

    kw = {}
    if stream:
        from praisonaiagents import OutputConfig
        kw["output"] = OutputConfig(stream=True)

    def agent(b, name, system, tools):
        # "openai/<name>": litellm's prefix for an OpenAI-compatible server; the served name follows it unchanged
        return Agent(name=name, instructions=system, model={"model": "openai/" + b[1], "timeout": 40},
                     base_url=b[0] + "/v1", api_key="x", tools=tools, retry=False, **kw)

    ptools = probes("P")
    if topology == "tool":
        helper = agent(Cb, "helper", SYS_C, probes("C"))
        ptools = ptools + [helper.as_tool("Ask the helper agent to do a task.", tool_name=ASK)]
    st = {"t": 0, "a": agent(P, "lead", SYS_P, ptools)}

    def turn(q):
        st["t"] += 1
        if topology == "switch" and st["t"] == 2:
            # the stored conversation, through JSON, continues on a second Agent on the other backend
            hist = json.loads(json.dumps(st["a"].chat_history))
            st["a"] = agent(Cb, "lead", SYS_P, probes("P"))
            st["a"].chat_history = hist
        a = st["a"]
        out = a.chat(q)
        if out is None:                 # the library's way of reporting a failed turn
            e = getattr(a, "_last_error", None)
            raise RuntimeError(f"praisonai chat() returned None (last_stop_reason={a.last_stop_reason}): "
                               f"{type(e).__name__}: {str(e)[:200]}")
        return out if isinstance(out, str) else str(out)
    return Driver(turn, lambda task: call(ASK, task=task))
