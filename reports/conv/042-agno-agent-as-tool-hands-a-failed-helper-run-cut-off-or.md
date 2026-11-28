# agno: agent-as-tool hands a failed helper run (cut off, or empty) to the lead as an ordinary result

- **Component**: agent framework / SDK — `agno` 3.2.1
- **Invariant violated**: DELEGATE: a failed helper is not reported as a success; tasks and answers arrive
- **Seen on**: 11 model format(s) (deepseekv31, gemma4, glm45, granite4, hermes3, kimik2, lfm2, llama33, minimaxm2, qwen3, qwen3coder); topologies tool; dialects chat; streaming and non-streaming; 126 violating checks
- **Status**: not filed by us; upstream search: **related** — https://github.com/agno-agi/agno/pull/6386, https://github.com/agno-agi/agno/issues/11537

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one agno tool deepseekv31 deepseekv31 --only=helper-empty
```

Scenario: the helper's model returns an empty answer.

Scenarios in which it shows: helper-empty, helper-engine-error, helper-truncated.

## Observed (one violating check)

```json
{
 "scenario": "helper-empty",
 "kind": "delegate:helper-failure-laundered",
 "turn": "0",
 "fault": "helper-empty",
 "lead_saw": ""
}
```

## Expected

a failed helper is not reported as a success; tasks and answers arrive.

## What the upstream tracker already says

> agno PR #6386, body: "This causes the team leader to receive an empty tool result string, making it unaware that the delegated member failed."
> agno#11537, body: "A parent `Team` can then record the partial text as a successful `delegate_task_to_member` result."

Both are open and describe a failed member run reaching the leader as a normal delegation result, but with other triggers: PR #6386 (since 2026-02) is the streaming path dropping the member's error text (it treats the non-streaming behaviour, error text as the tool output, as correct), and #11537 (2026-11-09) is a remote AgentOS member whose stream ends early. A local member whose reply was cut by the token limit or was empty is not reported. Searched: 'delegate_task_to_member error', 'member agent error returned team', 'member empty response team', 'team member failed run status error leader'
