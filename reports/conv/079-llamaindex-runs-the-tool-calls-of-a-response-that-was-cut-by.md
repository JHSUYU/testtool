# llamaindex: runs the tool calls of a response that was cut by the token limit

- **Component**: agent framework / SDK — `llamaindex` 0.14.26
- **Invariant violated**: ACT: tools run exactly when a model completed a call for them
- **Seen on**: 3 model format(s) (gemma4, glm45, qwen3coder); topologies handoff, single, single+compact, switch, tool; dialects chat, responses; streaming and non-streaming; 123 violating checks
- **Status**: not filed by us; upstream search: **related** — https://github.com/run-llama/llama_index/issues/24102, https://github.com/run-llama/llama_index/pull/24281
- **Real model output**: reproduced with the output of real models cut by a real token limit, on formats gemma4, lfm2, qwen3 (`python -m conv.realcut`; exact prompt, exact tokens)

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one llamaindex@responses single gemma4 gemma4 --only=fault-truncated-call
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
 "args": "{\"city\": \"Tokyo\", \"unit\": \"c\"}",
 "times": "1",
 "expect": "0"
}
```

## Expected

tools run exactly when a model completed a call for them.

## What the upstream tracker already says

> llama_index PR #24281, body: "`get_tool_calls_from_response` now raises a `ValueError` that names the truncation when the response has tool calls and the provider marked it as cut off."

The open issue describes cut-off (unparsable) arguments; a complete call with finish_reason='length' is not reported. The open fix PR #24281 would nevertheless cover it, because it rejects every tool call of a length-terminated reply. Not merged; installed version affected.
