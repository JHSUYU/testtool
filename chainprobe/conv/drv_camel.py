"""CAMEL (camel-ai 0.2.90, `camel`) as a conversation driver: `camel.agents.ChatAgent`.  Only public API.

  model       ModelFactory.create(model_platform=ModelPlatformType.OPENAI_COMPATIBLE_MODEL, model_type=<name>, url=<base>/v1,
              api_key="x", timeout=40, max_retries=0, model_config_dict={"stream": True} or {})
              ("model_config_dict ... will be fed into openai.ChatCompletion.create()"); ChatAgent(retry_attempts=1) turns
              the agent's own rate-limit retries off ("Maximum number of retry attempts for rate limit errors").
  tokens      token_counter=<a local character counter>.  The default is OpenAITokenCounter(GPT_4O_MINI), i.e. tiktoken,
              which DOWNLOADS its encoding file on first use; the documented `token_counter` argument keeps the run
              local.  It only feeds size estimates: the context limit of an unknown model name is 999_999_999, so
              nothing is ever summarised or cut.
  tools       FunctionTool(f, openai_tool_schema=...).  The schema CAMEL derives itself is OpenAI strict mode: every
              parameter required, defaults removed, optional ones typed [T, "null"], and it warns on every request
              that parameter descriptions are missing.  The documented override keeps name / parameters / defaults.
  session     the agent's own memory (ChatHistoryMemory): one ChatAgent per conversation, agent.step(q) per user turn
  limit       ChatAgent(max_iteration=MAXC): "Maximum number of model calling iterations allowed per step"
  streaming   model_config_dict["stream"] = True: step() returns a StreamingChatAgentResponse, which is iterated to
              the end (the tool loop runs inside the generator).  stream_accumulate=True ("partial streaming updates
              return accumulated content") makes the last update carry the whole text of the last model call; with the
              default (delta) the last update is one fragment or "".
  tool        hand-written: FunctionTool(ask_helper), which runs helper.step(task) on a NEW helper ChatAgent (backend Cb,
              SYS_C, its own probes) for every delegation, so the helper keeps no memory across delegations.  CAMEL's
              built-in camel.toolkits.AgentToolkit (agent_run_subagent) cannot express this topology: "The spawned
              sub-agent always uses the calling parent agent's model", with a generated system message and the
              parent's tools.  In streaming mode ChatAgent runs the calls of one model turn in parallel threads, which
              is the second reason for one helper object per delegation.
  switch      lead.save_memory(path) -> JSON file -> ChatAgent(system_message=None, model=<Cb>).load_memory_from_path(path).
              The second agent is built without a system message because the saved records contain the first agent's
              (ChatAgent.clone(with_memory=True) does the same, "To avoid duplicated system memory"); built with
              SYS_P it sends two system messages.

How a run that did not complete is reported (ChatAgent.step() mostly does not raise).  turn() raises when
  * response.terminated is True          (_step_terminate; in streaming mode also every model error:
                                          _create_error_response -> msgs=["Error: ..."], terminated=True, info["error"])
  * response.msgs is empty               (ChatAgentResponse: "If the list is empty, there is some error in message
                                          generation"; this is what an empty model answer becomes)
  * info["termination_reasons"] holds "length"      (the finish reason of the last model call: cut by the token limit)
  * info["termination_reasons"] holds "tool_calls"  (the step ended on a model turn that asked for tools: max_iteration)
The last two exist only without streaming: a streamed step reports finish_reasons ["stop"] or ["streaming"] whatever
the server said.  The same checks are applied to the helper's response inside ask_helper, so a failed helper is a tool
exception for the lead (which CAMEL turns into the tool result "Tool execution failed: ...").

Environment note: camel-ai 0.2.90 does `from mcp.server import FastMCP` / `from mcp.server.fastmcp import FastMCP`
while its toolkit classes are being defined; with mcp 2.x (FastMCP renamed to MCPServer) `import camel.agents` fails.
_import_camel() makes those two names resolve for the duration of the import and removes them again.  No CAMEL code is
changed and nothing on the ChatAgent path uses the class (only toolkit instances and to_mcp() do).  With mcp < 2 the
function does nothing.
"""
import inspect
import os
import sys
import tempfile
import types

from .common import ASK, MAXC, SYS_C, SYS_P, call, probes

TOPOLOGIES = ("single", "tool", "switch")
BUILTIN_DELEGATION = False          # ask_helper is a hand-written FunctionTool around helper.step()
JSON_TYPES = {str: "string", int: "integer", bool: "boolean", float: "number"}


def _import_camel():
    if "camel.agents" in sys.modules:
        return
    import mcp.server as ms
    shim = not hasattr(ms, "FastMCP") and hasattr(ms, "MCPServer")
    if shim:
        stub = types.ModuleType("mcp.server.fastmcp")
        stub.FastMCP = ms.FastMCP = ms.MCPServer
        sys.modules["mcp.server.fastmcp"] = stub
    try:
        import camel.agents  # noqa: F401
        import camel.toolkits  # noqa: F401
    finally:
        if shim:
            del ms.FastMCP
            sys.modules.pop("mcp.server.fastmcp", None)


def _schema(f, descriptions=None):
    """The OpenAI tool schema of a plain function: its name, docstring, parameters and defaults."""
    props, req = {}, []
    for n, p in inspect.signature(f).parameters.items():
        props[n] = {"type": JSON_TYPES.get(p.annotation, "string"), "description": (descriptions or {}).get(n, f"The {n}.")}
        if p.default is inspect.Parameter.empty:
            req.append(n)
        else:
            props[n]["default"] = p.default
    return {"type": "function", "function": {"name": f.__name__, "description": (f.__doc__ or f.__name__).strip(),
                                             "parameters": {"type": "object", "properties": props, "required": req}}}


def make(topology, P, Cb, stream, compact=False):
    _import_camel()
    from camel.agents import ChatAgent
    from camel.models import ModelFactory
    from camel.toolkits import FunctionTool
    from camel.types import ModelPlatformType
    from camel.utils import BaseTokenCounter

    from .drivers import Driver

    class Chars(BaseTokenCounter):          # local size estimate instead of tiktoken (which fetches its encoding file)
        def count_tokens_from_messages(self, messages):
            return sum(4 + len(str(m.get("content") or "")) // 4 + len(str(m.get("tool_calls") or "")) // 4 for m in messages)

        def encode(self, text):
            return list(range(len(text) // 4 + 1))

        def decode(self, token_ids):
            raise NotImplementedError

    def model(b):
        return ModelFactory.create(model_platform=ModelPlatformType.OPENAI_COMPATIBLE_MODEL, model_type=b[1], url=b[0] + "/v1", api_key="x",
                                   timeout=40, max_retries=0, model_config_dict={"stream": True} if stream else {}, token_counter=Chars())

    def tools(agent):
        return [FunctionTool(f, openai_tool_schema=_schema(f)) for f in probes(agent)]

    def agent(b, system, tls):
        return ChatAgent(system_message=system, model=model(b), tools=tls, max_iteration=MAXC, retry_attempts=1, stream_accumulate=True)

    def answer(r, who):
        """The final text of a finished step; a step the library reports as failed or incomplete raises."""
        if stream:
            for _ in r:                     # the tool loop runs while the stream is consumed
                pass
        info = r.info or {}
        if r.terminated:
            raise RuntimeError(f"camel {who}: step terminated: {info.get('error') or info.get('termination_reasons')}")
        if not r.msgs:
            raise RuntimeError(f"camel {who}: step returned no message (empty model answer)")
        why = [str(x) for x in info.get("termination_reasons") or []]
        if "length" in why:
            raise RuntimeError(f"camel {who}: the answer was cut by the token limit (termination_reasons {why})")
        if "tool_calls" in why:
            raise RuntimeError(f"camel {who}: the step ended on a tool-call turn, max_iteration={MAXC} reached (termination_reasons {why})")
        return r.msgs[-1].content

    ptools = tools("P")
    if topology == "tool":
        def ask_helper(task: str) -> str:
            """Ask the helper agent to do a task."""
            helper = agent(Cb, SYS_C, tools("C"))           # a new helper per delegation: no memory across delegations
            return answer(helper.step(task), "helper")
        ptools = ptools + [FunctionTool(ask_helper, openai_tool_schema=_schema(ask_helper, {"task": "The task for the helper agent."}))]
    st = {"t": 0, "a": agent(P, SYS_P, ptools)}

    def turn(q):
        st["t"] += 1
        if topology == "switch" and st["t"] == 2:
            # the stored conversation (system message included) is saved, reloaded and continued on the other backend
            path = os.path.join(tempfile.mkdtemp(prefix="conv_camel_"), "memory.json")
            st["a"].save_memory(path)
            st["a"] = agent(Cb, None, tools("P"))
            st["a"].load_memory_from_path(path)
        return answer(st["a"].step(q), "lead")
    return Driver(turn, lambda task: call(ASK, task=task))
