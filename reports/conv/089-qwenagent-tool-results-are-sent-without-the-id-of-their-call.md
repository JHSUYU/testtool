# qwenagent: tool results are sent without the id of their call

- **Component**: agent framework / SDK — `qwenagent` 0.0.34
- **Invariant violated**: LOG: the history a client sends is the log of what the server answered
- **Seen on**: 3 model format(s) (granite4, kimik2, lfm2); topologies single, switch, tool; dialects chat; streaming and non-streaming; 3556 violating checks
- **Status**: not filed by us; upstream search: **reported-open** — https://github.com/QwenLM/Qwen-Agent/pull/917

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one qwenagent single granite4 granite4 --only=long-loop
```

Scenario: nine rounds in one user turn: parallel calls, typed arguments, text next to a call, reasoning, a repeated call.

Scenarios in which it shows: delegate, delegate-parallel, empty-turn, fault-engine-error, fault-truncated-call, helper-empty, helper-engine-error, helper-truncated, long-loop, rich-then-more, three-turns, tool-error.

## Observed (one violating check)

```json
{
 "scenario": "long-loop",
 "kind": "log:tool-result-orphan",
 "agent": "P",
 "turn": "0"
}
```

## Expected

the history a client sends is the log of what the server answered.

## What the upstream tracker already says

> For a tool result (role function), it set the field id on the resulting role="tool" message
> id is not a recognized field, so the tool result is not matched to its call (and OpenAI-compatible servers reject the request).

Exact match, reported as a pull request that has been open since 2026-07-10 without maintainer action: _conv_qwen_agent_messages_to_oai writes `id` instead of `tool_call_id` on role 'tool' messages when use_raw_api=True. Not merged; the string tool_call_id does not occur in the installed qwen-agent 0.0.34. Related open report: #1029 / PR #1031 (duplicate tool_call ids for parallel calls).
