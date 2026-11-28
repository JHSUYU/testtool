# qwen3: own output is not reproduced in the next prompt (whitespace)

- **Component**: vLLM frontend, model format — `qwen3` (vLLM 0.34.0)
- **Invariant violated**: CLOSURE: the next prompt extends the previous prompt by exactly what the model emitted
- **Seen on**: 1 model format(s) (qwen3); topologies fallback, single, switch, tool; dialects anthropic, chat, responses; streaming and non-streaming; 2927 violating checks
- **Status**: not filed by us; upstream search: not checked for this finding

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one adk single qwen3 qwen3 --only=long-loop
```

Scenario: nine rounds in one user turn: parallel calls, typed arguments, text next to a call, reasoning, a repeated call.

Scenarios in which it shows: delegate, delegate-parallel, empty-turn, fallback-final-answer, fallback-mid-loop, fallback-rich-history, fault-engine-error, fault-truncated-call, helper-empty, helper-engine-error, helper-truncated, long-loop, reasoning-only-turn, rich-then-more, three-turns, tool-error.

## Observed (one violating check)

```json
{
 "scenario": "long-loop",
 "kind": "closure:whitespace",
 "agent": "P",
 "turn": "0",
 "backend": "qwen3",
 "at": "44",
 "emitted": "tart|>assistant\n<think>\n\n</think>\n\nChecking CANARY_pre1_XQZ\n<tool_call>\n{\"name\": \"get_weather\", \"arguments\": {\"city\": \"Rome\"}}\n</tool_call>",
 "replayed": "tart|>assistant\n<think>\n\n</think>\n\nChecking CANARY_pre1_XQZ\n\n<tool_call>\n{\"name\": \"get_weather\", \"arguments\": {\"city\": \"Rome\"}}\n</tool_call><|im_end|>\n<|im_star"
}
```

## Expected

the next prompt extends the previous prompt by exactly what the model emitted.
