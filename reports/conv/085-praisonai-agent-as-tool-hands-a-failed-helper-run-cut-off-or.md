# praisonai: agent-as-tool hands a failed helper run (cut off, or empty) to the lead as an ordinary result

- **Component**: agent framework / SDK — `praisonai` 1.8.2
- **Invariant violated**: DELEGATE: a failed helper is not reported as a success; tasks and answers arrive
- **Seen on**: 11 model format(s) (deepseekv31, gemma4, glm45, granite4, hermes3, kimik2, lfm2, llama33, minimaxm2, qwen3, qwen3coder); topologies tool; dialects chat; streaming and non-streaming; 183 violating checks
- **Status**: not filed by us; upstream search: not checked for this finding

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one praisonai tool deepseekv31 deepseekv31 --only=helper-truncated
```

Scenario: the helper's model output is cut by the token limit in the middle of a tool call.

Scenarios in which it shows: helper-empty, helper-engine-error, helper-truncated.

## Observed (one violating check)

```json
{
 "scenario": "helper-truncated",
 "kind": "delegate:helper-failure-laundered",
 "turn": "0",
 "fault": "helper-truncation",
 "lead_saw": "\"Handoff successful. helper response: \""
}
```

## Expected

a failed helper is not reported as a success; tasks and answers arrive.
