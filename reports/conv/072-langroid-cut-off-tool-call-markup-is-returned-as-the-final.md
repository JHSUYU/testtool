# langroid: cut-off tool-call markup is returned as the final answer

- **Component**: agent framework / SDK — `langroid` 0.70.4
- **Invariant violated**: END: a user turn ends with the model's final answer, after the scripted model calls
- **Seen on**: 6 model format(s) (granite4, hermes3, kimik2, lfm2, llama33, qwen3); topologies single, switch, tool; dialects chat; streaming and non-streaming; 56 violating checks
- **Status**: not filed by us; upstream search: **related** — https://github.com/langroid/langroid/issues/1291, https://github.com/langroid/langroid/pull/1292

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one langroid single granite4 granite4 --only=fault-truncated-call
```

Scenario: the second model call of the first user turn is cut by the token limit in the middle of a tool call (finish_reason=length); a second user turn follows.

Scenarios in which it shows: fault-truncated-call.

## Observed (one violating check)

```json
{
 "scenario": "fault-truncated-call",
 "kind": "fault:returned-as-answer",
 "turn": "0",
 "fault": "truncation",
 "out": "<tool_call>\n{\"name\": \"get_weather\", \"arguments\": {\"city\": \""
}
```

## Expected

a user turn ends with the model's final answer, after the scripted model calls.

## What the upstream tracker already says

> finish_reason is available on ChatDocument.metadata, but in the agent code the only value I found being checked is "content_filter"

#1291 / #1292 (see finding 45) cover native tool calls with cut-off arguments. The case here, a cut-off answer that arrives as plain text (the backend's parser left the unfinished call markup in content) and becomes the task's final answer, is not reported. Searched: 'finish_reason', 'finish_reason length', 'truncated response', 'truncated', 'length final answer'.
