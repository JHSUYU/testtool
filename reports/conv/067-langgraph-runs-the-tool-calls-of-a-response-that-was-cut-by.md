# langgraph: runs the tool calls of a response that was cut by the token limit

- **Component**: agent framework / SDK — `langgraph` LangChain 1.5.2 / LangGraph 1.2.24
- **Invariant violated**: ACT: tools run exactly when a model completed a call for them
- **Seen on**: 3 model format(s) (gemma4, glm45, qwen3coder); topologies single, single+compact, switch, tool; dialects anthropic, chat, responses; streaming and non-streaming; 192 violating checks
- **Status**: not filed by us; upstream search: **related** — https://github.com/langchain-ai/langchain/issues/41285
- **Real model output**: reproduced with the output of real models cut by a real token limit, on formats gemma4, lfm2, qwen3 (`python -m conv.realcut`; exact prompt, exact tokens)

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one langgraph@anthropic single gemma4 gemma4 --only=fault-truncated-call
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

> langchain#41285, comment 2026-10-19: "Both `finish_reason: "length"` and a stream that simply ends (no finish reason, no `[DONE]`) give the same result"

The open report covers cut-off (unparsable) streamed arguments. The finding here is a syntactically complete call in a reply with finish_reason='length' (non-streaming), which no issue describes. Searched both trackers: 'finish_reason length tool call', 'max_tokens truncated tool call executed', 'tool call with finish_reason length should not be executed', 'tool call executed finish_reason length complete arguments' -> nothing closer.
