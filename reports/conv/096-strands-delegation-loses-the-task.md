# strands: delegation loses the task

- **Component**: agent framework / SDK — `strands` 1.66.0
- **Invariant violated**: DELEGATE: a failed helper is not reported as a success; tasks and answers arrive
- **Seen on**: 10 model format(s) (deepseekv31, gemma4, glm45, granite4, hermes3, kimik2, lfm2, minimaxm2, qwen3, qwen3coder); topologies tool; dialects chat; streaming and non-streaming; 76 violating checks
- **Status**: not filed by us; upstream search: **related** — https://github.com/strands-agents/harness-sdk/pull/1932, https://github.com/strands-agents/harness-sdk/issues/4795, https://github.com/strands-agents/harness-sdk/pull/4749

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one strands tool deepseekv31 deepseekv31 --only=delegate-parallel
```

Scenario: the lead delegates two tasks and calls a tool in one model turn.

Scenarios in which it shows: delegate-parallel.

## Observed (one violating check)

```json
{
 "scenario": "delegate-parallel",
 "kind": "delegate:task-lost",
 "canary": "CANARY_task2_XQZ",
 "turn": "0"
}
```

## Expected

a failed helper is not reported as a success; tasks and answers arrive.

## What the upstream tracker already says

> strands harness-sdk PR #1932, review comment: "**Non-blocking acquire** (line 168): Returns error if agent is busy instead of blocking"
> strands harness-sdk PR #1932, review comment: "**Concurrent invocations race condition**: Documented as a known limitation following `GraphNode` pattern."

No issue reports that two calls to one agent tool in a single model turn lose one task. The refusal ('Agent ... is already processing a request') was introduced on purpose and reviewed in the PR that added AgentAsTool (#1932, merged 2026-03-26), so maintainers are likely to read the finding as a known limitation. Related open items: #4795 (TypeScript: the busy flag leaks after an early stream close) and PR #4749 (configurable concurrent-invocation modes, TypeScript). Searched: 'already processing a request', 'as_tool parallel', 'as_tool concurrent', 'ConcurrencyException as_tool', 'AgentAsTool
