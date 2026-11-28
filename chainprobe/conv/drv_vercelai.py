"""Vercel AI SDK (npm `ai` 7.0.181 + `@ai-sdk/openai-compatible` 3.0.94, zod 4.6.7; Node 22.12) as a conversation driver.

The SDK is a JavaScript library, so the agent lives in a small Node process (conv/js/vercelai_bridge.mjs) and this
module only talks to it over JSON lines on its stdin / stdout:

  -> {"op": "init", "topology", "P": [base, model], "C": [base, model], "stream", "sysP", "sysC", "maxSteps"}
  -> {"op": "turn", "q"}                 <- {"op": "done", "out"} | {"op": "error", "err": "Name: message"}
  <- {"op": "tool", "id", "agent": "P"|"C", "name", "args"}       -> {"id", "result"} | {"id", "error"}

Tools are NOT implemented in JavaScript: the bridge's `execute` functions ask this process, which calls the probe
function of conv.common (so executions are recorded and an injected tool failure reaches the SDK as a thrown Error).

What the bridge does (documented API only; docs = /bulk/agent-serving/node/vercelai/node_modules/ai/docs):

  model       createOpenAICompatible({name: "local", baseURL: base + "/v1", apiKey: "x"}).chatModel(model)
  loop        generateText / streamText({model, instructions, messages, tools, stopWhen: isStepCount(MAXC)})
              (03-ai-sdk-core/15-tools-and-tool-calling.mdx "Multi-Step Calls (using stopWhen)"; v7 names:
              `instructions` was `system`, `isStepCount` was `stepCountIs`).  streamText is read to its end with
              `for await (part of result.stream)`; an `error` part is raised after the stream has ended
              (03-ai-sdk-core/50-error-handling.mdx)
  tools       tool({description, inputSchema: z.object(...), execute}); optional fields are `.optional()` without
              defaults, so Python gets the arguments as the model sent them (after the SDK's schema validation)
  session     the documented pattern ("Response Messages"): messages + user message -> run -> append
              `result.responseMessages` (v7 name of result.response.messages); a failed turn leaves the list as it was
  tool        ask_helper({task}): a hand-written tool whose execute runs a second loop on the helper's backend with a
              fresh message list and returns `result.text` (03-agents/06-subagents.mdx, "Basic Subagent Without
              Streaming"), the tool's abortSignal passed through as documented there
  switch      from the second user turn on the same message list (through JSON once) runs on the other backend
  failures    generateText throws for HTTP errors and streamText reports them as `error` parts.  A run that the SDK
              reports as incomplete through fields only (finishReason "length", "error", "content-filter"; stoppedBy
              "stop-condition" = step limit) is raised by the bridge, for the lead (the turn fails) and, as in the
              other hand-written helpers of this directory, for the helper (the exception of ask_helper then becomes
              a tool-error result for the lead's model, which is the SDK's handling of a throwing tool)
  non-default maxRetries: 0 (default 2); timeout: {stepMs: 40000} (default: none; one step = one model call plus its
              local tool executions, so a lead step that runs ask_helper has 40 s for the whole helper run);
              stopWhen: isStepCount(MAXC) (default: one step)

`compact` is ignored (the SDK keeps no history itself).  Node resolves ES-module imports from the importing file, not
from NODE_PATH, so the bridge source is evaluated (`node --input-type=module -e <source>`) with the npm directory as
working directory.  No telemetry integration is registered (v7 emits telemetry only to registered integrations);
AI_SDK_LOG_WARNINGS=false; proxies are removed from the environment.  VAI_DEBUG=1 shows the bridge's stderr.

SDK behaviour seen with this configuration (none of it is the driver's; file names are relative to node_modules/ai):
  * an answer cut by the token limit is a normal result with finishReason "length" (text = the cut text); nothing is
    thrown (docs/03-agents/04-loop-control.mdx: "`finishReason` tells how its last call finished, e.g. `stop` or
    `length`").  The bridge raises it.
  * a cut tool call whose arguments are not JSON (streamed or not) is not executed; the SDK adds a tool-error
    (AI_InvalidToolInputError) for it and CALLS THE MODEL AGAIN although the step's finishReason is "length"
    (dist/index.js shouldStartNextStep: the "isTruncated" test only runs for steps without client tool calls).
    The next request carries the call with arguments "{}" (src/generate-text/to-response-messages.ts:98) and the
    parser error as its tool result; if the model then answers, the run ends with finishReason "stop".  Documented
    only in general ("those failed tool calls will be sent back to the LLM in the next step", tools doc, "Tool Call
    Repair"); loop-control.mdx says the loop continues until "A finish reasoning other than tool-calls is returned".
  * a COMPLETE tool call in an answer with finish_reason "length" is not executed and the run ends with finishReason
    "length" and an assistant tool call without result in responseMessages (src/generate-text/
    is-tool-execution-allowed-finish-reason.ts; CHANGELOG "Prevent automatic tool execution when a model call ends
    with an unsafe finish reason"; not in the docs).
  * an empty answer (finish_reason "stop") is a successful run with text "" and NO assistant message in
    responseMessages (to-response-messages.ts skips empty text), so the stored history continues with the next user
    message directly after the previous user message / tool result.  Not documented.
  * an exception in a tool's execute becomes a `tool-error` part and is sent to the model as the tool result
    ("Error: <message>"); the loop goes on (documented: "the AI SDK adds them as `tool-error` content parts to enable
    automated LLM roundtrips in multi-step scenarios").  A helper that throws is such a tool.
  * a provider error event inside a stream ends the step with finishReason "error" and keeps the partial text
    (docs/03-ai-sdk-core/65-lifecycle-callbacks.mdx: "A provider `error` chunk does not fail the step"); streamText
    never throws ("Errors become part of the stream and are not thrown").  The bridge raises the `error` part.
"""
from .common import ASK, MAXC, SYS_C, SYS_P, call, probes

TOPOLOGIES = ("single", "tool", "switch")
BUILTIN_DELEGATION = False          # ask_helper is a hand-written tool around a second generateText / streamText

NODE = "/bulk/agent-serving/node/node-v22.12.0-linux-x64/bin/node"
NPM_DIR = "/bulk/agent-serving/node/vercelai"       # package.json + node_modules (ai, @ai-sdk/openai-compatible, zod)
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

    bridge = os.path.join(os.path.dirname(os.path.abspath(__file__)), "js", "vercelai_bridge.mjs")
    env = {k: v for k, v in os.environ.items() if not k.lower().endswith("_proxy")}
    env["PATH"] = os.path.dirname(NODE) + os.pathsep + env.get("PATH", "")
    env["AI_SDK_LOG_WARNINGS"] = "false"
    env["NO_COLOR"] = "1"
    # the bridge's stderr (streamText's default onError prints there); shown when the bridge dies
    log = None if os.environ.get("VAI_DEBUG") else tempfile.TemporaryFile(prefix="vercelai_bridge_")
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
            raise RuntimeError("vercelai bridge is not running: " + st["dead"])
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
