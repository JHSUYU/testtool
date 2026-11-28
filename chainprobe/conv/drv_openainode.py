"""The tool runner of the official OpenAI Node SDK (npm `openai` 7.64.0; Node 22.12) as a conversation driver.

`client.chat.completions.runTools({...})` is the SDK's own automated function-calling loop ("A convenience helper for
using tool calls with the /chat/completions endpoint which automatically calls the JavaScript functions you provide
and sends their results back to the /chat/completions endpoint, looping as long as the model requests function
calls", src/resources/chat/completions/completions.ts).  In 7.64.0 it lives on `client.chat.completions` only
(`client.beta.chat` does not exist); the implementation is lib/AbstractChatCompletionRunner (`_runTools`),
lib/ChatCompletionRunner and lib/ChatCompletionStreamingRunner (+ lib/ChatCompletionStream).

The SDK is a JavaScript library, so the agent lives in a small Node process (conv/js/openainode_bridge.mjs) and this
module only talks to it over JSON lines on its stdin / stdout (the protocol of drv_vercelai.py):

  -> {"op": "init", "topology", "P": [base, model], "C": [base, model], "stream", "sysP", "sysC", "maxSteps"}
  -> {"op": "turn", "q"}                 <- {"op": "done", "out"} | {"op": "error", "err": "Name: message"}
  <- {"op": "tool", "id", "agent": "P"|"C", "name", "args"}       -> {"id", "result"} | {"id", "error"}

Tools are NOT implemented in JavaScript: the bridge's tool functions ask this process, which calls the probe function
of conv.common (so executions are recorded and an injected tool failure reaches the SDK as a thrown Error).

What the bridge does (public API only.  The package does not ship helpers.md and its README has no tool-runner
section; "documented" below means the JSDoc in node_modules/openai/src, paths relative to that directory):

  client      new OpenAI({baseURL: base + "/v1", apiKey: "x", maxRetries: 0, timeout: 40000})
  loop        client.chat.completions.runTools({model, messages, tools, stream}, {maxChatCompletions: MAXC});
              tools = [{type: "function", function: {name, description, parameters: <JSON schema>, function, parse:
              JSON.parse}}] (lib/RunnableFunction.ts, RunnableFunctionWithParse); the result is
              `await runner.finalContent()`
  tools       plain JSON-schema parameters, optional fields not in `required`; the object JSON.parse returns is sent to
              Python unchanged (the runner does not validate arguments against `parameters`)
  session     a `messages` array that starts with {role: "system", content: SYS_P}; per user turn: messages + user
              message -> runTools -> append what the run added.  `runner.messages` is the "Mutable conversation history,
              including initial input, assistant replies, and tool results" (lib/AbstractChatCompletionRunner.ts): it
              starts with the input messages, so only the part after them is appended.  A failed turn leaves the array
              as it was before the turn.  The stored assistant messages are the response objects (with response-only
              fields such as `parsed`, `refusal`, `reasoning_content`); the runner itself reduces every assistant
              message to request fields before each request (`toRequestMessage`: "Keep those on runner.messages for
              callers, but only replay valid request fields"), so reasoning is never sent back
  tool        ask_helper({task}): a tool whose function runs a second runTools on the helper's backend with
              [{system: SYS_C}, {user: task}] and the helper's tools and returns its finalContent()
  switch      from the second user turn on the same array (through JSON once) runs with a client on the other backend
  non-default maxRetries: 0 (default 2); timeout: 40000 ms (default 10 minutes); maxChatCompletions: MAXC (default 10,
              DEFAULT_MAX_CHAT_COMPLETIONS).  Everything else is the default: tool_choice "auto", tool calls of one
              answer executed concurrently (Promise.allSettled), no `strict`, no stream_options
  added check a run whose finalContent() is null / undefined is raised (lead: the turn fails; helper: ask_helper
              throws, which fails the lead's run, see below).  Nothing else is checked by the bridge.

`compact` is ignored (the SDK keeps no history itself).  Node resolves ES-module imports from the importing file, not
from NODE_PATH, so the bridge source is evaluated (`node --input-type=module -e <source>`) with the npm directory as
working directory.  Proxies are removed from the environment.  OAN_DEBUG=1 shows the bridge's stderr.

SDK behaviour with this configuration (none of it is the driver's; seen in the runs on the 12 backends and with a
local mock server, 7.64.0):
  * finish_reason "length" (text, or a tool call with complete or with cut JSON arguments; streamed or not): the run
    REJECTS with LengthFinishReasonError "Could not parse response content as the length limit was reached"; no tool
    of that answer is executed, the model is not called again, the answer is not in runner.messages.  Not streamed:
    lib/parser.ts parseChatCompletion ("@throws {LengthFinishReasonError} If generation stopped at its token limit."),
    which _createChatCompletion applies to every answer.  Streamed: lib/ChatCompletionStream.ts `_runTools` sets
    #rejectsUnfinishedTurns ("Rejects unfinished turns before tool callbacks while preserving ordinary stream and
    replay behavior."; CHANGELOG 7.17.0 "runners: reject unfinished turns in streaming runTools").  The failed turn is
    not stored, so the next user turn continues from the history before it (requirement of this driver).
    Any other finish_reason is ignored: a tool call in an answer with finish_reason "stop" is executed.
  * an empty answer: content "" -> a successful run, finalContent() is "" (`content ?? null`) and the assistant message
    with content "" is stored; content null / no content (what gemma4, glm45, gptoss, kimik2, llama33, qwen3coder
    return unstreamed, and a stream without content delta) -> finalContent() is null, nothing is thrown -> raised by
    the bridge.  Only the type says so (`finalContent(): Promise<string | null>`); the `finalContent` EVENT is
    documented as "Called at successful completion when the final assistant message contains nonempty text".
  * the step limit: after maxChatCompletions answers that all ask for tools the loop simply ends (no error, no event);
    runner.messages ends with a tool result and finalContent() is the content of the LAST ASSISTANT message: null when
    that message had only tool calls (-> raised by the bridge), but the interim text when it had text beside the calls
    (returned as the answer of the turn; the bridge cannot tell and adds no check).  Documented only as "Maximum chat
    completion requests before the tool runner finishes; defaults to 10."
  * an exception thrown by a tool function: the run rejects with OpenAIError(<message of the exception>) (`cause` =
    the exception) after all tool calls of that answer have settled, i.e. the other calls of the same answer ARE
    executed ("Wait for all side effects. Ordinary failures retain their existing behavior", _runTools;
    lib/EventStream.ts #handleError).  Nothing is sent to the model; the turn fails.  Not described in JSDoc.
    In contrast, an exception of `parse` (arguments that are not JSON, also "" for a call without arguments) IS sent
    to the model as the tool result ("Unexpected end of JSON input") and the loop goes on; so is an unknown tool name
    ("Invalid tool_call: ... Please try again").  Source only.
  * a failed helper is such a throwing tool: the lead's run rejects with the helper's error (a LengthFinishReasonError
    or APIError of the helper arrives unchanged, without any sign that it came from the helper).  A helper that answers
    "" is a successful tool with result "" (the lead goes on).  Nothing about nested runners is documented.
  * an HTTP error rejects the run (InternalServerError: "500 ..."), an error event inside a stream too (APIError).
  * reasoning is never sent back (toRequestMessage), also inside a tool loop: an answer that had only reasoning is
    replayed as an assistant message with its (whitespace) content.
  * every OpenAIError has name "Error"; the bridge reports the constructor name instead ("LengthFinishReasonError: ..").
"""
from .common import ASK, MAXC, SYS_C, SYS_P, call, probes

TOPOLOGIES = ("single", "tool", "switch")
BUILTIN_DELEGATION = False          # ask_helper is a hand-written tool function around a second runTools

NODE = "/bulk/agent-serving/node/node-v22.12.0-linux-x64/bin/node"
NPM_DIR = "/bulk/agent-serving/node/openainode"     # package.json + node_modules (openai, zod)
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

    bridge = os.path.join(os.path.dirname(os.path.abspath(__file__)), "js", "openainode_bridge.mjs")
    env = {k: v for k, v in os.environ.items() if not k.lower().endswith("_proxy")}
    env["PATH"] = os.path.dirname(NODE) + os.pathsep + env.get("PATH", "")
    env["NO_COLOR"] = "1"
    for k in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "OPENAI_ORG_ID", "OPENAI_PROJECT_ID", "OPENAI_LOG"):
        env.pop(k, None)            # the client is configured by the bridge only
    # the bridge's stderr; shown when the bridge dies
    log = None if os.environ.get("OAN_DEBUG") else tempfile.TemporaryFile(prefix="openainode_bridge_")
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
            raise RuntimeError("openainode bridge is not running: " + st["dead"])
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
