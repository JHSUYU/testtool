# haystack: runs the tool calls of a response that was cut by the token limit

- **Component**: agent framework / SDK — `haystack` 3.5.0
- **Invariant violated**: ACT: tools run exactly when a model completed a call for them
- **Seen on**: 3 model format(s) (gemma4, glm45, qwen3coder); topologies single, switch, tool; dialects chat; streaming and non-streaming; 62 violating checks
- **Status**: not filed by us; upstream search: **related** — https://github.com/deepset-ai/haystack/issues/12300, https://github.com/deepset-ai/haystack/pull/12303
- **Real model output**: reproduced with the output of real models cut by a real token limit, on formats gemma4 (`python -m conv.realcut`; exact prompt, exact tokens)

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one haystack single gemma4 gemma4 --only=fault-truncated-call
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

> Treat a tool-call-free assistant reply with that finish reason as a text Agent exit, while retaining the retry behavior for other empty replies

#12300 (closed as completed, fixed by #12303, merged) made the Agent look at finish_reason 'length', but only to stop retrying an empty, tool-call-free reply. A reply that was cut by the limit and still carries a complete tool call is not covered by the issue or the fix, and the installed haystack-ai 3.5.0 (which should contain #12303; the issue was filed against 2.31.0) still runs the call. Searched: 'finish_reason length tool call', 'finish_reason length tool_calls', 'truncated tool call', 'max_tokens tool call', 'length tool calls executed', 'incomplete tool call arguments'.
