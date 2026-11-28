# crewai: agent-as-tool hands a failed helper run (cut off, or empty) to the lead as an ordinary result

- **Component**: agent framework / SDK — `crewai` 1.15.45
- **Invariant violated**: DELEGATE: a failed helper is not reported as a success; tasks and answers arrive
- **Seen on**: 11 model format(s) (deepseekv31, gemma4, glm45, granite4, hermes3, kimik2, lfm2, llama33, minimaxm2, qwen3, qwen3coder); topologies tool; dialects chat; streaming and non-streaming; 182 violating checks
- **Status**: not filed by us; upstream search: **not-found** — 

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one crewai tool deepseekv31 deepseekv31 --only=helper-engine-error
```

Scenario: the helper's backend fails.

Scenarios in which it shows: helper-empty, helper-engine-error, helper-truncated.

## Observed (one violating check)

```json
{
 "scenario": "helper-engine-error",
 "kind": "delegate:helper-failure-laundered",
 "turn": "0",
 "fault": "helper-engine",
 "lead_saw": "      helper says CANARY_cfin1_XQZ"
}
```

## Expected

a failed helper is not reported as a success; tasks and answers arrive.
