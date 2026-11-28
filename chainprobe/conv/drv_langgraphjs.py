"""LangChain.js / LangGraph.js (npm `langchain` 1.6.8 createAgent, `@langchain/langgraph` 1.7.5, `@langchain/openai` 1.8.5,
`@langchain/core` 1.5.1, zod 4.6.7; Node 22.12) as a conversation driver: the JavaScript counterpart of drivers.mk_langgraph.

The library is JavaScript, so the agent lives in a small Node process (conv/js/langgraphjs_bridge.mjs) and this module
only talks to it over JSON lines on its stdin / stdout (the protocol of conv/drv_vercelai.py):

  -> {"op": "init", "topology", "P": [base, model], "C": [base, model], "stream", "sysP", "sysC", "maxSteps"}
  -> {"op": "turn", "q"}                 <- {"op": "done", "out"} | {"op": "error", "err": "Name: message"}
  <- {"op": "tool", "id", "agent": "P"|"C", "name", "args"}       -> {"id", "result"} | {"id", "error"}

Tools are NOT implemented in JavaScript: the bridge's tool functions ask this process, which calls the probe function
of conv.common (so executions are recorded and an injected tool failure reaches the library as a thrown Error).

What the bridge does (documented API only; docs = JSDoc in /bulk/agent-serving/node/langgraphjs/node_modules/langchain/
dist/agents/{index,types,ReactAgent}.d.ts):

  model       new ChatOpenAI({model, apiKey: "x", configuration: {baseURL: base + "/v1"}, maxRetries: 0, timeout: 40000,
              streaming}); requests go to POST /v1/chat/completions (useResponsesApi defaults to false)
  agent       createAgent({model, tools, systemPrompt, checkpointer: new MemorySaver()})
  tools       tool(fn, {name, description, schema: z.object(...)}); optional fields are `.optional()` without defaults,
              so Python gets the arguments as the model sent them (after the library's schema validation)
  session     the checkpointer with one thread_id for the whole conversation; a turn is
              agent.invoke({messages: [{role: "user", content: q}]}, {configurable: {thread_id}, recursionLimit}) and
              returns the text of the last message
  tool        ask_helper({task}): a hand-written tool that invokes a second createAgent (helper backend, no checkpointer,
              so every delegation is a fresh conversation) and returns the text of its last message
  switch      from the second user turn on a second createAgent on the other backend, SAME checkpointer and thread_id
  non-default maxRetries: 0 (default 6, with backoff); timeout: 40000 ms (default: the OpenAI client's); recursionLimit:
              2 * MAXC + 6 (default 25); streaming as asked;
              globalThis.fetch only lets requests to the two backends through (see "network" below)
  added check a finished run whose last message still has tool calls is raised (nothing else is checked)

Library behaviour seen with this configuration (none of it is the driver's; paths are relative to node_modules):
  * wire defaults: the system prompt is sent as content parts ([{type: "text", text}]; types.d.ts: "When a string is
    provided, it's converted to a single text block internally"); every assistant message that is sent back carries
    `name: "model"` (langchain/dist/agents/withAgentName.js: "If you're using an agent built with createAgent, name is
    automatically set"), every tool message the tool's name; streaming requests carry `stream_options`.
  * failures are reported in two ways.  HTTP errors, in-stream error events and the recursion limit (GraphRecursionError)
    are thrown.  A response cut by the token limit is NOT: invoke() resolves and only
    `messages.at(-1).response_metadata.finish_reason == "length"` says so.  The bridge does not look at it.
  * streamed tool call cut by the token limit: the argument fragments are completed with parsePartialJson
    (@langchain/core/dist/messages/utils.js collapseToolCallChunks; its doc only says "Attempts to parse the concatenated
    string as JSON") and the tool RUNS with the completed arguments ('{"city": "Tok' -> get_weather(city="Tok")); when
    a required field is missing the schema check fails instead and the model is called again with an error tool message.
  * the same cut call without streaming: JSON.parse fails, the call becomes an `invalid_tool_calls` entry (documented:
    "the invalid tool call is captured in the `invalid_tool_calls` array rather than throwing an error"), the run ends
    as if it had succeeded and returns the message's text; the next request replays the broken call from
    additional_kwargs.tool_calls without a tool result.  A COMPLETE call in a response with finish_reason "length" runs.
  * an empty answer is a successful run that returns ""; the empty assistant message stays in the thread.  Not documented.
  * a tool exception does not stop the run: the default ToolNode handler turns it into a tool message
    "<error>\n Please fix your mistakes." with status "error" and the model is called again
    (langchain/dist/agents/nodes/ToolNode.js: "Catches all tool execution errors and converts them to ToolMessage. This
    allows the LLM to see the error and potentially retry with different arguments.").  Arguments that fail the schema
    give "Error invoking tool ... with error: <error.stack>", i.e. a JavaScript stack trace with local paths goes to
    the model (langchain/dist/agents/errors.js ToolInvocationError).  An unknown tool name gives "Error: X is not a
    valid tool, try one of [...]".
  * a helper is an ordinary tool: its HTTP error becomes such an error tool message; a helper answer that was cut by
    the token limit or is empty is returned to the lead's model as a normal tool result (nothing in the library or in
    the sub-agent pattern checks the helper's finish_reason).
  * after a turn that raised, the user message of that turn is already in the checkpoint: the next turn's request has
    two user messages in a row.
  * network: with `streaming: true` ChatOpenAI estimates token usage after every call (@langchain/openai/dist/
    chat_models/completions.js `_generate` -> getNumTokens) and @langchain/core/dist/utils/tiktoken.js downloads the
    encoding from https://tiktoken.pages.dev/js/<encoding>.json.  Not documented in the typings.  The bridge refuses
    every request that is not for one of the two backends; the library then falls back to length / 4 (a console.warn).

`compact` is ignored.  Node resolves ES-module imports from the importing file, not from NODE_PATH, so the bridge source
is evaluated (`node --input-type=module -e <source>`) with the npm directory as working directory.
LANGCHAIN_TRACING_V2=false, LANGSMITH_TRACING=false, LangSmith keys and proxies are removed from the bridge's
environment.  LGJS_DEBUG=1 shows the bridge's stderr.
"""
from .common import ASK, MAXC, SYS_C, SYS_P, call, probes

TOPOLOGIES = ("single", "tool", "switch")
BUILTIN_DELEGATION = False          # ask_helper is a hand-written tool around a second createAgent

NODE = "/bulk/agent-serving/node/node-v22.12.0-linux-x64/bin/node"
NPM_DIR = "/bulk/agent-serving/node/langgraphjs"    # package.json + node_modules (langchain, @langchain/*, zod)
_LIVE = {}                          # pid -> (process, stderr file) of the bridges that are still running


def _kill(proc, log):
    _LIVE.pop(proc.pid, None)
    try:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)
        for f in (proc.stdin, proc.stdout, log):
            try:
                if f is not None:
                    f.close()
            except Exception:  # noqa
                pass
    except Exception:  # noqa
        pass


def make(topology, P, Cb, stream, compact=False):
    import atexit
    import json
    import os
    import subprocess
    import tempfile
    import weakref

    from .drivers import Driver

    bridge = os.path.join(os.path.dirname(os.path.abspath(__file__)), "js", "langgraphjs_bridge.mjs")
    env = {k: v for k, v in os.environ.items() if not k.lower().endswith("_proxy")}
    env["PATH"] = os.path.dirname(NODE) + os.pathsep + env.get("PATH", "")
    env["LANGCHAIN_TRACING_V2"] = "false"       # no LangSmith tracing: nothing leaves the machine
    env["LANGSMITH_TRACING"] = "false"
    for k in ("LANGCHAIN_API_KEY", "LANGSMITH_API_KEY", "LANGCHAIN_ENDPOINT", "LANGSMITH_ENDPOINT", "LANGCHAIN_TRACING"):
        env.pop(k, None)
    env["NO_COLOR"] = "1"
    log = None if os.environ.get("LGJS_DEBUG") else tempfile.TemporaryFile(prefix="langgraphjs_bridge_")
    with open(bridge, encoding="utf-8") as f:
        source = f.read()
    proc = subprocess.Popen([NODE, "--input-type=module", "-e", source], cwd=NPM_DIR, env=env, stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=log, text=True, encoding="utf-8", bufsize=1)
    if not _LIVE:
        atexit.register(lambda: [_kill(*v) for v in list(_LIVE.values())])
    _LIVE[proc.pid] = (proc, log)
    fns = {"P": {f.__name__: f for f in probes("P")}, "C": {f.__name__: f for f in probes("C")}}
    st = {"dead": None}

    def tell(obj):
        proc.stdin.write(json.dumps(obj, ensure_ascii=False) + "\n")
        proc.stdin.flush()

    def stderr_tail():
        try:
            log.seek(0)
            return log.read()[-600:].decode("utf-8", "replace").strip()
        except Exception:  # noqa
            return ""

    def turn(q):
        if st["dead"]:
            raise RuntimeError("langgraphjs bridge is not running: " + st["dead"])
        try:
            tell({"op": "turn", "q": q})
            while True:
                line = proc.stdout.readline()
                if not line:
                    raise EOFError(f"bridge exited (code {proc.poll()}): {stderr_tail()}")
                try:
                    m = json.loads(line)
                except ValueError:
                    continue                            # not a protocol line
                if not isinstance(m, dict) or "op" not in m:
                    continue
                if m["op"] == "tool":
                    try:
                        reply = {"id": m["id"], "result": fns[m["agent"]][m["name"]](**(m.get("args") or {}))}
                    except Exception as e:  # noqa   (an injected tool failure, or arguments the function does not take)
                        reply = {"id": m["id"], "error": str(e)}
                    tell(reply)
                elif m["op"] == "done":
                    return m["out"]
                elif m["op"] == "error":
                    break
        except BaseException as e:      # the pipe broke or the turn was interrupted: the bridge is out of step
            st["dead"] = f"{type(e).__name__}: {e}"
            _kill(proc, log)
            raise
        raise RuntimeError(m["err"])

    try:
        tell({"op": "init", "topology": topology, "P": list(P), "C": list(Cb), "stream": bool(stream), "sysP": SYS_P,
              "sysC": SYS_C, "maxSteps": MAXC})
    except Exception as e:  # noqa
        st["dead"] = f"{type(e).__name__}: {e}"
    drv = Driver(turn, lambda task: call(ASK, task=task))
    weakref.finalize(drv, _kill, proc, log)             # the bridge ends with its Driver (each conversation makes a new one)
    return drv
