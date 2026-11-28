# smolagents: delegation loses the task

- **Component**: agent framework / SDK — `smolagents` 1.26.0
- **Invariant violated**: DELEGATE: a failed helper is not reported as a success; tasks and answers arrive
- **Seen on**: 5 model format(s) (gemma4, hermes3, kimik2, minimaxm2, qwen3coder); topologies tool; dialects chat; streaming and non-streaming; 12 violating checks
- **Status**: not filed by us; upstream search: **reported-open** — https://github.com/huggingface/smolagents/issues/1781, https://github.com/huggingface/smolagents/pull/1957

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one smolagents tool gemma4 gemma4 --stream --only=delegate-parallel
```

Scenario: the lead delegates two tasks and calls a tool in one model turn.

Scenarios in which it shows: delegate-parallel.

## Observed (one violating check)

```json
{
 "scenario": "delegate-parallel",
 "kind": "delegate:task-lost",
 "canary": "CANARY_task1_XQZ",
 "turn": "0"
}
```

## Expected

a failed helper is not reported as a success; tasks and answers arrive.

## What the upstream tracker already says

> smolagents#1781, body: "When calling the same managed agent multiple times **in one step in parallel**, all calls produce identical or very similar results instead of executing independently."
> smolagents#1781, body: "all __call___ methods would be on the same agent instance, therefore sharing and overwriting the agent state."

Same trigger (several calls to one managed agent in one step, run in the tool thread pool on one object) and same effect (one task's state overwrites the other). Open since 2025-09-22 with label bug; fix PR #1957 was closed unmerged by a maintainer on 2026-11-15 (backlog / needs-assigned-issue policy). The installed 1.26.0 is affected.
