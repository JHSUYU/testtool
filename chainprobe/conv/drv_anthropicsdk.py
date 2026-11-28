"""The tool runner of the Anthropic Python SDK (anthropic 2.14.0) as a conversation driver.  Only documented public API.

  client      anthropic.Anthropic(base_url=<backend>, api_key="x", max_retries=0, timeout=40); the SDK appends
              /v1/messages (the runner lives under client.beta, so the path is /v1/messages?beta=true)
  tools       the probe functions wrapped with anthropic.beta_tool ("Create a FunctionTool from a function with automatic
              schema inference", lib/tools/_beta_functions.py)
  loop        client.beta.messages.tool_runner(model=, max_tokens=2048, system=, tools=, messages=, max_iterations=MAXC)
              ("Run the tools the model calls until it stops asking for them, yielding each assistant message",
              resources/beta/messages/messages.py); consumed by iterating it; the last yielded message is the final one
  stream      tool_runner(..., stream=True) -> BetaStreamingToolRunner: every iteration yields a BetaMessageStream, which
              is read to its end and then asked for get_final_message()
  session     The runner keeps nothing between runs and has no public read of its history, so the application mirrors
              it while iterating (the pattern the SDK documentation gives for carrying a runner's history over):
                  messages.append({"role": "user", "content": q})
                  for message in runner:
                      messages.append(message.to_param())                 # BetaMessage.to_param(): "so it can be passed
                                                                          #  back to the API as an input message"
                      if message.stop_reason == "tool_use":               # the only stop reason on which the runner
                          r = runner.generate_tool_call_response()        #  itself runs tools (_STOP_REASON_STEPS);
                          if r is not None: messages.append(r)            #  the response is cached, so the runner
                                                                          #  reuses it and no tool runs twice
              generate_tool_call_response() is not called for any other stop reason: it "runs them whatever it is"
              (docstring of deferred_tool_calls), which the runner itself does not do for a turn that ends the loop.
              Nothing is rolled back when a run raises: what was mirrored up to the failure stays in the list.
  tool        ask_helper(task): a hand-written beta_tool that runs a second tool runner on the helper's backend with
              system=SYS_C, a fresh message list and the helper's probe tools, and returns the text of its final message
  switch      from the second user turn on a second client (the other backend) continues the same message list, which
              passes through JSON at the switch: SDK objects are converted with BaseModel.to_dict(mode="json")

Everything else is the SDK's default.  In particular `thread` is not passed: by default the runner "runs over a message
thread ..., so each turn sends only new messages.  Pass `thread=False` to send the full history every turn"
(docstring of tool_runner).  Setting the environment variable ASDK_THREAD=0 makes this driver pass thread=False; it is
unset in normal runs.  The runner's compaction control is not used (`compact` is ignored).
"""
from .common import ASK, MAXC, SYS_C, SYS_P, call, probes

TOPOLOGIES = ("single", "tool", "switch")
BUILTIN_DELEGATION = False


def make(topology, P, Cb, stream, compact=False):
    import json
    import os

    from anthropic import Anthropic, beta_tool

    from .drivers import Driver

    extra = {"thread": False} if os.environ.get("ASDK_THREAD") == "0" else {}      # documented opt-out; off unless asked for
    if stream:
        extra["stream"] = True

    def client(b):
        return Anthropic(base_url=b[0], api_key="x", max_retries=0, timeout=40)

    def run(cl, model, system, tools, messages):
        """One run of the tool runner over `messages`; the list is extended with what the runner produced."""
        runner = cl.beta.messages.tool_runner(model=model, max_tokens=2048, system=system, tools=tools, messages=list(messages),
                                              max_iterations=MAXC, **extra)
        last = None
        for item in runner:
            if stream:
                for _ in item:              # read the reply's events to the end
                    pass
                last = item.get_final_message()
            else:
                last = item
            messages.append(last.to_param())
            if last.stop_reason == "tool_use":
                results = runner.generate_tool_call_response()
                if results is not None:
                    messages.append(results)
        return "" if last is None else "".join(b.text for b in last.content if b.type == "text")

    def tools(agent):
        return [beta_tool(f) for f in probes(agent)]
    ptools = tools("P")
    if topology == "tool":
        helper, ctools = client(Cb), tools("C")

        @beta_tool
        def ask_helper(task: str) -> str:
            """Ask the helper agent to do a task."""
            return run(helper, Cb[1], SYS_C, ctools, [{"role": "user", "content": task}])
        assert ask_helper.name == ASK
        ptools = ptools + [ask_helper]
    st = {"t": 0, "cl": client(P), "model": P[1], "messages": []}

    def plain(o):
        return o.to_dict(mode="json")       # a response object (content block) kept in the history

    def turn(q):
        st["t"] += 1
        if topology == "switch" and st["t"] == 2:
            # the stored conversation, serialised and reloaded, continues on the other backend
            st["messages"] = json.loads(json.dumps(st["messages"], default=plain))
            st["cl"], st["model"] = client(Cb), Cb[1]
        st["messages"].append({"role": "user", "content": q})
        return run(st["cl"], st["model"], SYS_P, ptools, st["messages"])
    return Driver(turn, lambda task: call(ASK, task=task))
