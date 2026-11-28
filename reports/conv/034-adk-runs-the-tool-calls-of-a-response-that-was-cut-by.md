# adk: runs the tool calls of a response that was cut by the token limit

- **Component**: agent framework / SDK — `adk` 2.14.1
- **Invariant violated**: ACT: tools run exactly when a model completed a call for them
- **Seen on**: 3 model format(s) (gemma4, glm45, qwen3coder); topologies single, switch, tool; dialects chat; streaming and non-streaming; 62 violating checks
- **Status**: not filed by us; upstream search: **related** — https://github.com/google/adk-python/issues/4482, https://github.com/google/adk-python/issues/6716, https://github.com/google/adk-python/pull/7558, https://github.com/google/adk-python/pull/8192
- **Real model output**: reproduced with the output of real models cut by a real token limit, on formats gemma4 (`python -m conv.realcut`; exact prompt, exact tokens)

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one adk single gemma4 gemma4 --only=fault-truncated-call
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

> adk-python#4482, body: "When `finish_reason == "length"` (which LiteLLM returns when `MAX_TOKENS` is hit), the accumulated `function_calls` dict is never yielded and is silently discarded."
> adk-python#6716, collaborator comment 2026-08-14: "The guard in _finalize_tool_call_response only checks JSON validity when finish_reason=='length' so a stream that just dies mid-tool-call slips right past it."

The LiteLlm history explains the finding: #4482 (closed completed 2026-03-10) made the adapter emit tool calls of a length-terminated reply instead of dropping them, and the guard added with it (see #6716, closed completed 2026-09-08) rejects them only when the arguments do not parse. All later reports and fixes (#6716, PR #7558 for Claude, PR #8192 for OpenAILlm, open) are about unparsable arguments. A complete call with finish_reason='length' still runs in the installed 2.14.1 and is not reported. Searched: 'finish_reason length tool call LiteLlm', 'MAX_TOKENS function call executed', 'tool 
