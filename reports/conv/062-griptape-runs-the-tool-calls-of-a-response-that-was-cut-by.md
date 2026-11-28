# griptape: runs the tool calls of a response that was cut by the token limit

- **Component**: agent framework / SDK — `griptape` 1.13.0
- **Invariant violated**: ACT: tools run exactly when a model completed a call for them
- **Seen on**: 3 model format(s) (gemma4, glm45, qwen3coder); topologies single, switch, tool; dialects chat; streaming and non-streaming; 38 violating checks
- **Status**: not filed by us; upstream search: **not-found** — https://github.com/griptape-ai/griptape/issues/2333

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one griptape single gemma4 gemma4 --only=fault-truncated-call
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
