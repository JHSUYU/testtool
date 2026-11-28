# qwen25: own output is not reproduced in the next prompt (whitespace)

- **Component**: vLLM frontend, model format — `qwen25` (vLLM 0.34.0)
- **Invariant violated**: CLOSURE: the next prompt extends the previous prompt by exactly what the model emitted
- **Seen on**: 1 model format(s) (qwen25); topologies single, switch, tool; dialects anthropic, chat, responses; streaming and non-streaming; 84 violating checks
- **Status**: not filed by us; upstream search: not checked for this finding

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one echo@anthropic single qwen25 qwen25 --only=long-loop
```

Scenario: nine rounds in one user turn: parallel calls, typed arguments, text next to a call, reasoning, a repeated call.

Scenarios in which it shows: long-loop, rich-then-more.

## Observed (one violating check)

```json
{
 "scenario": "long-loop",
 "kind": "closure:whitespace",
 "agent": "P",
 "turn": "0",
 "backend": "qwen25",
 "at": "25",
 "emitted": "m_end|>\n<|im_start|>assistant\nChecking CANARY_pre1_XQZ\n<tool_call>\n{\"name\": \"get_weather\", \"arguments\": {\"city\": \"Rome\"}}\n</tool_call>",
 "replayed": "m_end|>\n<|im_start|>assistant\nChecking CANARY_pre1_XQZ\n\n<tool_call>\n{\"name\": \"get_weather\", \"arguments\": {\"city\": \"Rome\"}}\n</tool_call><|im_end|>\n<|im_star"
}
```

## Expected

the next prompt extends the previous prompt by exactly what the model emitted.
