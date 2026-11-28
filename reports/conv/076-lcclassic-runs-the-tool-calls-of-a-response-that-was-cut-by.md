# lcclassic: runs the tool calls of a response that was cut by the token limit

- **Component**: agent framework / SDK — `lcclassic` 1.1.0
- **Invariant violated**: ACT: tools run exactly when a model completed a call for them
- **Seen on**: 3 model format(s) (gemma4, glm45, qwen3coder); topologies single, switch, tool; dialects chat; streaming and non-streaming; 62 violating checks
- **Status**: not filed by us; upstream search: **related** — https://github.com/langchain-ai/langchain/issues/41285
- **Real model output**: reproduced with the output of real models cut by a real token limit, on formats gemma4, lfm2, qwen3 (`python -m conv.realcut`; exact prompt, exact tokens)

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one lcclassic single gemma4 gemma4 --only=fault-truncated-call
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

> langchain#41285, body: "No error or stack trace. The bug is silent: a tool call whose arguments were cut off by the end of the stream comes out as a valid-looking tool call."

Nearest report only: #41285 is the langchain-core streaming path (which AgentExecutor also uses when it streams) and concerns unparsable arguments. A complete call under finish_reason='length' executed by AgentExecutor is not reported. Searched: 'AgentExecutor finish_reason length', 'create_tool_calling_agent max_tokens truncated', 'max_tokens reached tool call still executed', 'tool call with finish_reason length should not be executed'.
