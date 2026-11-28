# qwenagent: an extra model call after an empty model turn

- **Component**: agent framework / SDK — `qwenagent` 0.0.34
- **Invariant violated**: END: a user turn ends with the model's final answer, after the scripted model calls
- **Seen on**: 3 model format(s) (granite4, kimik2, lfm2); topologies single, switch, tool; dialects chat; streaming and non-streaming; 30 violating checks
- **Status**: not filed by us; upstream search: **reported-open** — https://github.com/QwenLM/Qwen-Agent/issues/645, https://github.com/QwenLM/Qwen-Agent/pull/988

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one qwenagent single granite4 granite4 --only=empty-turn
```

Scenario: the model returns an empty answer; a second user turn follows.

Scenarios in which it shows: empty-turn, helper-empty.

## Observed (one violating check)

```json
{
 "scenario": "empty-turn",
 "kind": "end:extra-model-call",
 "turn": "0",
 "agent": "P",
 "ran": "3",
 "scripted": "2"
}
```

## Expected

a user turn ends with the model's final answer, after the scripted model calls.

## What the upstream tracker already says

> the loop will keep running with empty output until num_llm_calls_available == 0
> With the default MAX_LLM_CALL_PER_RUN=20, an empty first round makes 20 identical model requests before returning [].

Exact match: #645 (open since 2025-07-14) reports that an empty model answer does not end FnCallAgent._run and the model is called again; PR #988 (open since 2026-10-03) gives the root cause (the break sits inside `if output:`) and a fix. Not merged; the installed 0.0.34 still has that loop (agents/fncall_agent.py). #982 / PR #983 are the sibling report for ReActChat.
