# semantickernel: agent-as-tool hands a failed helper run (cut off, or empty) to the lead as an ordinary result

- **Component**: agent framework / SDK — `semantickernel` 1.47.0
- **Invariant violated**: DELEGATE: a failed helper is not reported as a success; tasks and answers arrive
- **Seen on**: 10 model format(s) (deepseekv31, gemma4, glm45, granite4, hermes3, kimik2, llama33, minimaxm2, qwen3, qwen3coder); topologies tool; dialects chat; streaming and non-streaming; 104 violating checks
- **Status**: not filed by us; upstream search: **not-found** — 

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one semantickernel tool deepseekv31 deepseekv31 --only=helper-truncated
```

Scenario: the helper's model output is cut by the token limit in the middle of a tool call.

Scenarios in which it shows: helper-empty, helper-truncated.

## Observed (one violating check)

```json
{
 "scenario": "helper-truncated",
 "kind": "delegate:helper-failure-laundered",
 "turn": "0",
 "fault": "helper-truncation",
 "lead_saw": ""
}
```

## Expected

a failed helper is not reported as a success; tasks and answers arrive.
