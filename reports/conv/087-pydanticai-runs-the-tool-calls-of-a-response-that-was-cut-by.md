# pydanticai: runs the tool calls of a response that was cut by the token limit

- **Component**: agent framework / SDK — `pydanticai` 2.71.0
- **Invariant violated**: ACT: tools run exactly when a model completed a call for them
- **Seen on**: 3 model format(s) (gemma4, glm45, qwen3coder); topologies single, switch, tool; dialects anthropic, chat, responses; streaming and non-streaming; 186 violating checks
- **Status**: not filed by us; upstream search: **related** — https://github.com/pydantic/pydantic-ai/issues/12399, https://github.com/pydantic/pydantic-ai/pull/13125, https://github.com/pydantic/pydantic-ai/pull/12407
- **Real model output**: reproduced with the output of real models cut by a real token limit, on formats gemma4 (`python -m conv.realcut`; exact prompt, exact tokens)

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one pydanticai@anthropic single gemma4 gemma4 --only=fault-truncated-call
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

> pydantic-ai#12399, body (maintainer plan): "Cut-off JSON that still validates is accepted. Plain text stays the output."
> pydantic-ai PR #13125, body: "Arguments that parse but that the schema or an output validator rejects keep their retry."

#12399 (opened by a maintainer 2026-11-03, closed completed by PR #12407 on 2026-11-11) is the umbrella issue for replies cut at max_tokens; follow-ups #13125 and #14125 raise IncompleteToolCall only when the arguments do not parse. A complete function-tool call in a length-terminated reply is not reported as a defect; the maintainers' stated scope treats arguments that parse as not cut off, so the finding is close to intended behaviour. Searched: 'finish_reason length tool call', 'IncompleteToolCall', 'check_incomplete_tool_call', 'length finish_reason tool call arguments valid executed anywa
