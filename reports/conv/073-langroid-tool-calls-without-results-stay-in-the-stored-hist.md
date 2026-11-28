# langroid: tool calls without results stay in the stored history after a failure

- **Component**: agent framework / SDK — `langroid` 0.70.4
- **Invariant violated**: LOG: the history a client sends is the log of what the server answered
- **Seen on**: 10 model format(s) (deepseekv31, gemma4, glm45, granite4, hermes3, kimik2, lfm2, minimaxm2, qwen3, qwen3coder); topologies single, switch, tool; dialects chat; streaming and non-streaming; 188 violating checks
- **Status**: not filed by us; upstream search: **related** — https://github.com/langroid/langroid/issues/1063, https://github.com/langroid/langroid/pull/1070

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one langroid single deepseekv31 deepseekv31 --only=tool-error
```

Scenario: one of two parallel tools raises; a second user turn follows.

Scenarios in which it shows: tool-error.

## Observed (one violating check)

```json
{
 "scenario": "tool-error",
 "kind": "log:tool-result-missing",
 "agent": "P",
 "turn": "1",
 "n": "2"
}
```

## Expected

the history a client sends is the log of what the server answered.

## What the upstream tracker already says

> its tool_call_id never got there, self.oai_tool_calls kept the call pending forever

#1063 (closed as completed, fixed by #1070, merged 2026-07-25) has the same end state, a tool call left without its result in the history, but a different trigger: a tool that returns an empty result, not a tool that raises. Nothing found for the exception path. Searched: 'tool exception history', 'tool exception tool_call_id history', 'dangling tool call', 'orphan tool', 'handler exception tool_call', 'tool_calls must be followed by tool messages', 'tool call history after error'.
