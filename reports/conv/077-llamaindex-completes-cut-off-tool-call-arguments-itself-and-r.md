# llamaindex: completes cut-off tool-call arguments itself and runs the tool

- **Component**: agent framework / SDK — `llamaindex` 0.14.26
- **Invariant violated**: ACT: tools run exactly when a model completed a call for them
- **Seen on**: 9 model format(s) (deepseekv31, glm45, hermes3, kimik2, lfm2, llama33, minimaxm2, qwen3, qwen3coder); topologies handoff, single, single+compact, switch, tool; dialects chat, responses; streaming and non-streaming; 151 violating checks
- **Status**: not filed by us; upstream search: **reported-open** — https://github.com/run-llama/llama_index/issues/24102, https://github.com/run-llama/llama_index/pull/24281, https://github.com/run-llama/llama_index/pull/24103
- **Real model output**: reproduced with the output of real models cut by a real token limit, on formats gemma4, lfm2, qwen3 (`python -m conv.realcut`; exact prompt, exact tokens)

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one llamaindex@responses single kimik2 kimik2 --only=fault-truncated-call
```

Scenario: the second model call of the first user turn is cut by the token limit in the middle of a tool call (finish_reason=length); a second user turn follows.

Scenarios in which it shows: fault-truncated-call, helper-truncated.

## Observed (one violating check)

```json
{
 "scenario": "fault-truncated-call",
 "kind": "act:executed-uncompleted-call",
 "agent": "P",
 "tool": "get_weather",
 "args": "{\"city\": null, \"unit\": \"c\"}",
 "times": "1",
 "expect": "0"
}
```

## Expected

tools run exactly when a model completed a call for them.

## What the upstream tracker already says

> llama_index#24102, body: "The repaired dict lands in `tool_calls`, `invalid_tool_calls` stays empty, and `FunctionAgent` executes it."
> llama_index#24102, body: "Nothing in that path looks at whether the reply actually finished."

Exact match (get_tool_calls_from_response + parse_partial_json, FunctionAgent runs the repaired call). Open since 2026-11-09 (reporter simin-yuan; llama-index-core 0.14.25 and main), no maintainer reply. The reporter's fix PR #24103 was closed unmerged; PR #24281 (open, another contributor) would bump llama-index-llms-openai 0.9.0 -> 0.9.1, so the installed 0.14.26 / 0.9.0 is affected. The issue links a public harness (agent-faultbench) built for this class of test.
