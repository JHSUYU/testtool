"""OpenAI Agents SDK for JavaScript (npm `@openai/agents` 0.22.0 with `openai` 7.64.0, zod 4.6.7; Node 22.12) as a
conversation driver.

The SDK is a JavaScript library, so the agent lives in a small Node process (conv/js/openaiagentsjs_bridge.mjs) and
this module only talks to it over JSON lines on its stdin / stdout (the protocol of conv/drv_vercelai.py):

  -> {"op": "init", "topology", "P": [base, model], "C": [base, model], "stream", "sysP", "sysC", "maxSteps"}
  -> {"op": "turn", "q"}                 <- {"op": "done", "out"} | {"op": "error", "err": "Name: message"}
  <- {"op": "tool", "id", "agent": "P"|"C", "name", "args"}       -> {"id", "result"} | {"id", "error"}

Tools are NOT implemented in JavaScript: the bridge's `execute` functions ask this process, which calls the probe
function of conv.common (so executions are recorded and an injected tool failure reaches the SDK as a thrown Error).

What the bridge does (public API only; the npm packages ship no guide pages, so "documented" below means the JSDoc in
the typings, D = /bulk/agent-serving/node/openaiagentsjs/node_modules/@openai/agents-core/dist,
O = .../@openai/agents-openai/dist):

  model       new OpenAIChatCompletionsModel(new OpenAI({baseURL: base + "/v1", apiKey: "x", maxRetries: 0,
              timeout: 40000}), model), one model object per backend (Chat Completions, not the default Responses API)
  agent       new Agent({name, instructions: SYS_P | SYS_C, model, tools})
  loop        run(agent, input, {maxTurns: MAXC, stream}); a streamed run is awaited with `result.completed`
              (D/result.d.ts: "Await this promise to ensure that the stream has been completed if you are not
              consuming the stream directly"), then `result.error` is raised if set
  tools       tool({name, description, parameters: z.object(...), execute}), optional fields `.optional()`.  Zod
              parameters are only possible with the default strict mode (D/tool.d.ts: "Zod schemas are not supported
              without strict: true"), and in strict mode the SDK sends every optional field as REQUIRED and nullable:
                get_weather  {"type":"object","properties":{"city":{"type":"string"},"unit":{"anyOf":[{"type":"string"},
                             {"type":"null"}]}},"required":["city","unit"],"additionalProperties":false}, "strict": true
                lookup       limit -> anyOf[number|null] (z.int() arrives as "number"), exact -> anyOf[boolean|null],
                             required: ["query","limit","exact"]
              Calls that omit an optional field (what the scripts do) and calls that send null are both accepted by
              the SDK's validation; Python gets the arguments the model sent, without the nulls
  session     `result.history` (D/result.d.ts: "This can be used as inputs for the next agent run"): the next run
              gets [...history, {role: "user", content: q}]; a failed turn keeps the history from before the turn.
              (`session:` objects exist too; the only bundled local one, MemorySession, is "intended for demos or
              tests. Not recommended for production use", D/memory/memorySession.d.ts.)
  tool        helper.asTool({toolName: "ask_helper", toolDescription}) -- the SDK's own agent-as-tool; its schema on
              the wire is {"input": string} ("Defaults to `{ input: string }`"), so deleg(task) is
              ask_helper(input=task).  The nested run is the SDK's: fresh input per call, default maxTurns (10),
              NOT streamed even when the lead's run is (asTool streams only for an `onStream` handler), parallel
              ask_helper calls run concurrently
  switch      from the second user turn on the same history (through JSON once) is run with a lead agent whose model
              is on the other backend
  failures    run() throws for HTTP errors, MaxTurnsExceededError, ModelBehaviorError.  What is reported through
              fields only is raised by the bridge: `error` of a streamed result, pending `interruptions`, a result
              without `finalOutput`.  None of them was seen in the runs.
  non-default tracing off (setTracingDisabled(true) + OPENAI_AGENTS_DISABLE_TRACING=1; the default exporter posts
              traces to api.openai.com); OpenAI client maxRetries: 0 (default 2), timeout: 40000 (default 10 min);
              maxTurns: MAXC for the lead's run (default 10)

`compact` is ignored (the history is the caller's).  Node resolves ES-module imports from the importing file, not from
NODE_PATH, so the bridge source is evaluated (`node --input-type=module -e <source>`) with the npm directory as working
directory.  OPENAI_API_KEY / OPENAI_BASE_URL / proxies are removed from the bridge's environment.  OAJS_DEBUG=1 shows
the bridge's stderr.

SDK behaviour seen with this configuration (none of it is the driver's; checked against a scripted local server,
streamed and not, and in the runs on the puppets):
  * history on the wire: an assistant text is sent back as a list of parts, [{"type": "text", "text": ...}], and
    after a NON-streamed call that part also carries the other fields of the server's message (role, reasoning,
    tool_calls: O/openaiChatCompletionsModel.mjs keeps them as `providerData` of the text part); reasoning goes back
    as a top-level `reasoning` field of the assistant message.
  * token limit (finish_reason "length"): the Chat Completions model class has no field for it (output items are
    always `status: "completed"`; the finish reason survives only in `rawResponses[].providerData` of a non-streamed
    call).  Text cut by the limit is returned as the run's final output and stored as a normal assistant turn.  A
    tool call in such an answer is treated like any other: complete JSON arguments -> executed; incomplete JSON ->
    not executed, the tool result is "An error occurred while parsing tool arguments. Please try again with valid
    JSON." and the model is called again, the cut arguments string staying in the history (D/tool.d.ts,
    errorFunction: "`Runner` handles malformed JSON before invoking the tool and returns fixed feedback").  Only an
    answer with finish_reason "length" and nothing in it throws ModelBehaviorError
    (O/openaiChatCompletionsTruncation.mjs).  The treatment of "length" is in no JSDoc.
  * an empty answer: `content: ""` in a non-streamed call is a final output "" (the run ends, an empty assistant
    turn is stored); `content: null`, a streamed empty answer and a reasoning-only answer are no final output, and
    the model is called again with the same input until MaxTurnsExceededError (D/run.d.ts, Runner.run: "If there is
    a final output ... the loop terminates ... Else, we run tool calls (if any), and re-run the loop").  The
    difference between "" and null / streamed is not documented.
  * an exception in a tool's execute becomes the tool result "An error occurred while running the tool." and the
    loop goes on; the exception text does not reach the model (D/tool.d.ts, errorFunction: "Without an output
    schema, the default returns a fixed generic error message").
  * a helper (asTool) whose run throws (HTTP error, empty answer cut by the limit) is such a failing tool: the lead's
    model gets the same generic text.  A helper answer that is cut by the limit or empty is returned to the lead as
    the tool's result (customOutputExtractor: "... prefer text from the latest model response, falling back to the
    final output"); asTool's JSDoc says nothing about failed or incomplete helper runs.
"""
from .common import ASK, MAXC, SYS_C, SYS_P, call, probes

TOPOLOGIES = ("single", "tool", "switch")
BUILTIN_DELEGATION = True           # ask_helper is the SDK's own helper.asTool(...)

NODE = "/bulk/agent-serving/node/node-v22.12.0-linux-x64/bin/node"
NPM_DIR = "/bulk/agent-serving/node/openaiagentsjs"     # package.json + node_modules (@openai/agents, openai, zod)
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

    bridge = os.path.join(os.path.dirname(os.path.abspath(__file__)), "js", "openaiagentsjs_bridge.mjs")
    env = {k: v for k, v in os.environ.items()
           if not k.lower().endswith("_proxy") and k not in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "OPENAI_ORG_ID", "OPENAI_PROJECT_ID")}
    env["PATH"] = os.path.dirname(NODE) + os.pathsep + env.get("PATH", "")
    env["OPENAI_AGENTS_DISABLE_TRACING"] = "1"          # the documented switch; the bridge also calls setTracingDisabled(true)
    env["NO_COLOR"] = "1"
    # the bridge's stderr (SDK warnings); shown when the bridge dies
    log = None if os.environ.get("OAJS_DEBUG") else tempfile.TemporaryFile(prefix="openaiagentsjs_bridge_")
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
            raise RuntimeError("openaiagentsjs bridge is not running: " + st["dead"])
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
    drv = Driver(turn, lambda task: call(ASK, input=task))
    weakref.finalize(drv, _kill, proc, log)             # the bridge ends with its Driver (each conversation makes a new one)
    return drv
