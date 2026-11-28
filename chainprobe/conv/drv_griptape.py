"""Griptape (griptape 1.13.0) as a conversation driver: `griptape.structures.Agent` on OpenAiChatPromptDriver.

Only public API, used the way the docstrings / the library's own tools show it:
  model       OpenAiChatPromptDriver(model=..., base_url=..., api_key=..., use_native_tools=True, stream=...,
              max_attempts=1, client=openai.OpenAI(..., max_retries=0, timeout=40), tokenizer=SimpleTokenizer(...)).
              `client` ("An `openai.OpenAI` client") is the only place where the SDK's own retries and timeout can be
              set; max_attempts=1 turns off the driver's own retry loop (ExponentialBackoffMixin, default 2 attempts).
              The default tokenizer is tiktoken-based (it may download an encoding) and gives an unknown model a
              2041-token input window against which ConversationMemory prunes runs; SimpleTokenizer is the library's
              offline tokenizer (the Ollama driver's default), here with a window that the scenarios never reach.
  system      Agent(rules=[Rule(SYS)]).  Griptape renders its own system prompt (templates/tasks/prompt_task/system.j2)
              and puts the rules at its end ('Ruleset name: Default Ruleset ... Rule #1\\n<SYS>'), so the marker
              reaches the server verbatim inside the framework's default system prompt.
  tools       a BaseTool subclass with three @activity methods (schemas as schema.Schema).  The name on the wire is
              always `<tool name>_<activity name>` (BaseTool.to_native_tool_name; the tool name may not contain "_"),
              and it is split again at the first "_" (ToolAction.from_native_tool_name), so the bare names `lookup`
              and `ping` cannot be produced.  Wire names here: Probe_get_weather, Probe_lookup, Probe_ping; the
              arguments are flat on the wire (the {"values": ...} wrapper is added at dispatch time only).
              => Driver.tool_alias maps wire name -> probe name; no argument unwrapping is needed.
  limit       Agent(max_subtasks=MAXC): at most MAXC model calls per user turn, then the run ends with
              ErrorArtifact("Exceeded tool limit of N subtasks per task").
  session     the Agent's own ConversationMemory (default), one Agent object per conversation.
  tool        StructureRunTool(name="AskHelper", structure_run_driver=LocalStructureRunDriver(create_structure=...)):
              the library's structure-as-tool.  Wire name AskHelper_run_structure, arguments {"args": [<task>]}; the
              factory builds a fresh helper Agent for every delegation; the tool result is the helper's output artifact.
  switch      ConversationMemory.to_dict() -> JSON -> ConversationMemory.from_dict(), given to a second Agent
              (conversation_memory=...) that runs on the other backend.
  streaming   the prompt driver's `stream` flag.
`compact` is ignored.

Griptape does not raise when a run fails: BaseTask.run() catches every exception and stores an ErrorArtifact as the
task output (also for a failed model request and for the subtask limit).  turn() raises in that case (see `turn`).
"""
from .common import MAXC, SYS_C, SYS_P, call, probes

TOPOLOGIES = ("single", "tool", "switch")
BUILTIN_DELEGATION = True           # StructureRunTool + LocalStructureRunDriver

PROBE = "Probe"                     # tool names may only contain letters and digits
HELPER = "AskHelper"
TOOL_ALIAS = {f"{PROBE}_{n}": n for n in ("get_weather", "lookup", "ping")}     # name on the wire -> probe name
DELEGATE = f"{HELPER}_run_structure"


def make(topology, P, Cb, stream, compact=False):
    import json
    import logging

    import openai
    from attrs import define, field
    from griptape.artifacts import ErrorArtifact, TextArtifact
    from griptape.configs import Defaults
    from griptape.drivers.prompt.openai import OpenAiChatPromptDriver
    from griptape.drivers.structure_run.local import LocalStructureRunDriver
    from griptape.memory.structure import ConversationMemory
    from griptape.rules import Rule
    from griptape.structures import Agent
    from griptape.tokenizers import SimpleTokenizer
    from griptape.tools import BaseTool, StructureRunTool
    from griptape.utils.decorators import activity
    from schema import Literal, Optional, Schema

    from .drivers import Driver

    # Griptape logs every task, subtask and caught exception to stdout through its own "griptape" logger (INFO)
    logging.getLogger(Defaults.logging_config.logger_name).setLevel(logging.CRITICAL)

    @define
    class Probe(BaseTool):
        fns: dict = field(factory=dict, kw_only=True)

        @activity(config={"description": "Get weather for a city.",
                          "schema": Schema({Literal("city"): str, Optional(Literal("unit")): str})})
        def get_weather(self, params: dict) -> TextArtifact:
            return TextArtifact(self.fns["get_weather"](**params["values"]))

        @activity(config={"description": "Look something up.",
                          "schema": Schema({Literal("query"): str, Optional(Literal("limit")): int, Optional(Literal("exact")): bool})})
        def lookup(self, params: dict) -> TextArtifact:
            return TextArtifact(self.fns["lookup"](**params["values"]))

        @activity(config={"description": "Ping."})
        def ping(self, params: dict) -> TextArtifact:
            return TextArtifact(self.fns["ping"]())

    def probe(agent):
        return Probe(name=PROBE, fns={f.__name__: f for f in probes(agent)}, install_dependencies_on_init=False)

    def prompt_driver(b):
        return OpenAiChatPromptDriver(
            model=b[1], base_url=b[0] + "/v1", api_key="x", use_native_tools=True, stream=bool(stream), max_attempts=1,
            client=openai.OpenAI(base_url=b[0] + "/v1", api_key="x", max_retries=0, timeout=40),
            tokenizer=SimpleTokenizer(characters_per_token=4, max_input_tokens=60000, max_output_tokens=4096))

    def agent(b, system, tools, **kw):
        return Agent(prompt_driver=prompt_driver(b), rules=[Rule(system)], tools=tools, max_subtasks=MAXC, **kw)

    def lead_tools():
        tools = [probe("P")]
        if topology == "tool":
            tools.append(StructureRunTool(
                name=HELPER, description="Ask the helper agent to do a task.", install_dependencies_on_init=False,
                structure_run_driver=LocalStructureRunDriver(create_structure=lambda: agent(Cb, SYS_C, [probe("C")]))))
        return tools

    st = {"t": 0, "a": agent(P, SYS_P, lead_tools())}

    def turn(q):
        st["t"] += 1
        if topology == "switch" and st["t"] == 2:
            # the stored conversation, serialised and reloaded, continues on the other backend
            mem = ConversationMemory.from_dict(json.loads(json.dumps(st["a"].conversation_memory.to_dict())))
            st["a"] = agent(Cb, SYS_P, lead_tools(), conversation_memory=mem)
        a = st["a"]
        a.run(q)
        out = a.output
        if isinstance(out, ErrorArtifact):
            # a failed run is not an exception in Griptape: the task output is an ErrorArtifact (and Structure.after_run
            # has already stored it in the conversation memory as this turn's answer)
            exc = f"{type(out.exception).__name__}: " if out.exception is not None else ""
            raise RuntimeError("griptape: the run ended with an ErrorArtifact: " + exc + out.to_text())
        return out.value if isinstance(out.value, str) else out.to_text()

    d = Driver(turn, lambda task: call(DELEGATE, args=[task]))
    d.tool_alias = dict(TOOL_ALIAS)
    return d
