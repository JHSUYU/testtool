"""Qwen-Agent (qwen-agent 0.0.34) as a conversation driver: `qwen_agent.agents.Assistant` on an OpenAI-compatible server.

Only documented options (README of the installed package = qwen_agent-0.0.34.dist-info/METADATA, and docstrings):

  model       llm = {"model": ..., "model_server": base + "/v1", "api_key": "x", "generate_cfg": {...}}   (README, "Using an
              OpenAI API compatible model service")
  native      generate_cfg["use_raw_api"] = True   (README, "How to pass LLM parameters to the Agent?":
  tool calls  "# Using the API's native tool call interface / # 'use_raw_api': True").  Without it the library renders the
              tools into the prompt with its own template ("nous") and parses the text itself.  With it the request
              carries `tools` (llm/base.py raw_chat) and the answer's `tool_calls` are used (llm/oai.py _chat_stream).
  streaming   NOT selectable in this mode: llm/base.py:222 asserts "`use_raw_api` only support full stream!!!" and
              Agent._call_llm defaults to stream=True, so every request is sent with "stream": true.  `stream` is ignored.
  retries     generate_cfg["max_retries"] = 0 (the library's own retry loop; 0 is also its default, and the loop is not
              used at all on the raw-API path).  The openai client is built inside the library (llm/oai.py:78,
              openai.OpenAI(base_url, api_key)) and its SDK default of 2 retries cannot be set through the config.
  timeout     generate_cfg["request_timeout"] = 40  (llm/oai.py:75 maps it to the SDK's per-request `timeout`; source only,
              not in the README)
  tools       BaseTool subclasses (`name`, `description`, `parameters` as a JSON schema, `call(self, params, **kwargs)`),
              passed to `function_list` as INSTANCES ("One list of tool name, tool configuration or Tool object"), so the
              global registry of @register_tool is not touched and the names on the wire are the plain probe names.
              `call` parses `params` with json5.loads as in the README example.
  session     the README loop: messages.append({"role": "user", ...}); for response in bot.run(messages=messages): ...;
              messages.extend(response).  `run` yields growing lists; the last one is the response of the turn.  A turn
              that raises leaves the stored list as it was.
  delegation  a hand-written tool ask_helper(task) that runs a helper Assistant on the other backend on a fresh message
              list and returns the text of its last message (no agent-as-tool adapter in the library)
  switch      a second Assistant on the other backend continues on the same message list (dicts), which goes through
              JSON at the switch
  limit       the library's default budget of 20 model calls per run (settings.MAX_LLM_CALL_PER_RUN) is kept.  When it
              is used up, `run` simply ends (no exception, no status): the response then ends with a tool call / tool
              result or is empty.  final() raises in that case.
`compact` is ignored.  QWEN_AGENT_DEFAULT_WORKSPACE (settings.py) is pointed to the temp directory, because creating an
Assistant creates `<workspace>/tools/...` under the current directory otherwise.

Library behaviour seen on the wire with this configuration (none of it is the driver's, none of it is in the README):
  * llm/oai.py:140-146 builds FunctionCall(name=tc.function.name, arguments=tc.function.arguments) from the FIRST
    streamed tool-call delta.  vLLM's parsers for hermes3, qwen3, gemma4, llama33, glm45, minimaxm2, deepseekv31 and
    qwen3coder send that delta with the name only (no `arguments`), so `arguments` is None and pydantic raises
    "ValidationError: 1 validation error for FunctionCall / arguments / Input should be a valid string": every turn with
    a tool call fails on these backends.  kimik2, gptoss, granite4 and lfm2 put `arguments` in the first delta and run.
  * llm/base.py:443-447 sends a tool result as {"role": "tool", "content", "name", "extra": {"function_id"}, "id"}:
    there is no `tool_call_id` (the string does not occur in the package).
  * `finish_reason` is never read: an answer cut by the token limit is used as it is (a cut call is passed to the tool,
    whose json5 error becomes the tool result; a cut answer without text counts as an empty answer).
  * agents/fncall_agent.py:89-106: an empty model answer does not end the run, the model is called again (same request).
  * agent.py:191-203: an exception in a tool (also in ask_helper, i.e. a failed helper) is returned to the model as the
    tool result "An error occurred when calling tool `...`" with the traceback; only ToolServiceError/DocParserError pass.
"""
import json
import os
import tempfile

from .common import ASK, SYS_C, SYS_P, call, probes

TOPOLOGIES = ("single", "tool", "switch")
BUILTIN_DELEGATION = False          # the helper is exposed with a hand-written tool


def make(topology, P, Cb, stream, compact=False):
    os.environ.setdefault("QWEN_AGENT_DEFAULT_WORKSPACE", os.path.join(tempfile.gettempdir(), "qwen_agent_workspace"))
    import json5
    from qwen_agent.agents import Assistant
    from qwen_agent.tools.base import BaseTool

    from .drivers import Driver

    def llm(b):
        return {"model": b[1], "model_server": b[0] + "/v1", "api_key": "x",
                "generate_cfg": {"use_raw_api": True, "max_retries": 0, "request_timeout": 40}}

    class Probe(BaseTool):
        def __init__(self, agent):
            super().__init__()
            self.fn = {f.__name__: f for f in probes(agent)}[self.name]

        def call(self, params, **kwargs):
            return self.fn(**json5.loads(params))

    class GetWeather(Probe):
        name = "get_weather"
        description = "Get weather for a city."
        parameters = {"type": "object", "properties": {"city": {"type": "string"}, "unit": {"type": "string", "default": "c"}},
                      "required": ["city"]}

    class Lookup(Probe):
        name = "lookup"
        description = "Look something up."
        parameters = {"type": "object", "properties": {"query": {"type": "string"}, "limit": {"type": "integer", "default": 5},
                                                       "exact": {"type": "boolean", "default": False}}, "required": ["query"]}

    class Ping(Probe):
        name = "ping"
        description = "Ping."
        parameters = {"type": "object", "properties": {}, "required": []}

    def tools(agent):
        return [GetWeather(agent), Lookup(agent), Ping(agent)]

    def final(rsp, who):
        """The text of the last message of a finished run.  The library has no status for a run that used up its
        model-call budget (or got nothing from the model): the response just ends without an answer -> raise."""
        last = rsp[-1] if rsp else None
        if last is None or last.get("role") != "assistant" or last.get("function_call"):
            raise RuntimeError(f"qwen-agent {who}: the run ended without a final answer "
                               f"({'empty response' if last is None else 'last message: ' + str(last.get('role'))})")
        c = last.get("content")
        return c if isinstance(c, str) else "".join(i.get("text") or "" for i in c or [])

    def run(agent, messages):
        rsp = []
        for rsp in agent.run(messages=messages):          # yields the growing response; the last one is complete
            pass
        return rsp

    ptools = tools("P")
    if topology == "tool":
        helper = Assistant(llm=llm(Cb), system_message=SYS_C, function_list=tools("C"))

        class AskHelper(BaseTool):
            name = ASK
            description = "Ask the helper agent to do a task."
            parameters = {"type": "object", "properties": {"task": {"type": "string"}}, "required": ["task"]}

            def call(self, params, **kwargs):          # a fresh helper conversation per delegation
                return final(run(helper, [{"role": "user", "content": json5.loads(params)["task"]}]), "helper")
        ptools = ptools + [AskHelper()]
    lead = Assistant(llm=llm(P), system_message=SYS_P, function_list=ptools)
    lead2 = Assistant(llm=llm(Cb), system_message=SYS_P, function_list=ptools) if topology == "switch" else lead
    st = {"t": 0, "messages": []}

    def turn(q):
        a = lead if st["t"] == 0 else lead2
        st["t"] += 1
        if topology == "switch" and st["t"] == 2:          # the stored conversation is reloaded and continues on the other backend
            st["messages"] = json.loads(json.dumps(st["messages"]))
        messages = st["messages"] + [{"role": "user", "content": q}]
        rsp = run(a, messages)
        st["messages"] = messages + rsp
        return final(rsp, "lead")
    return Driver(turn, lambda task: call(ASK, task=task))
