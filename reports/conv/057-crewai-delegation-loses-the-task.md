# crewai: delegation loses the task

- **Component**: agent framework / SDK — `crewai` 1.15.45
- **Invariant violated**: DELEGATE: a failed helper is not reported as a success; tasks and answers arrive
- **Seen on**: 10 model format(s) (deepseekv31, gemma4, glm45, granite4, hermes3, kimik2, lfm2, minimaxm2, qwen3, qwen3coder); topologies tool; dialects chat; streaming and non-streaming; 76 violating checks
- **Status**: not filed by us; upstream search: **related** — https://github.com/crewAIInc/crewAI/issues/7332, https://github.com/crewAIInc/crewAI/pull/7333

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one crewai tool deepseekv31 deepseekv31 --only=delegate-parallel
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

> crewAI#7332, body: "An `Agent` holds a single `agent_executor`, and `create_agent_executor()` mutates that field. Concurrent async tasks race on it and then both invoke it."
> crewAI#7332, body: "The guard looks correct — concurrent entry really would corrupt the state. The problem is that Crew schedules concurrent tasks onto one executor in the first place."

Same root cause and the same error string ('Executor is already running. Cannot invoke the same executor instance concurrently.'), different trigger: two async_execution tasks on one agent, not two delegation tool calls to one coworker in a single model turn. Open since 2026-09-08, confirmed by a third party on 1.15.32; fix PR #7333 ('give each async task its own executor') is open. Whether that PR also covers the delegation path was not checked. Searched: 'Executor is already running', 'parallel delegation', 'delegate work coworker parallel tool calls', 'delegate_work same coworker twice conc
