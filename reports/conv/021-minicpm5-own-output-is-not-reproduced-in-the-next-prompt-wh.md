# minicpm5: own output is not reproduced in the next prompt (whitespace)

- **Component**: vLLM frontend, model format — `minicpm5` (vLLM 0.34.0)
- **Invariant violated**: CLOSURE: the next prompt extends the previous prompt by exactly what the model emitted
- **Seen on**: 1 model format(s) (minicpm5); topologies single, switch, tool; dialects anthropic, chat; streaming only; 28 violating checks
- **Status**: not filed by us; upstream search: not checked for this finding

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one echo@anthropic single minicpm5 minicpm5 --stream --only=long-loop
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
 "backend": "minicpm5",
 "at": "25",
 "emitted": "m_end|>\n<|im_start|>assistant\nChecking CANARY_pre1_XQZ\n<function name=\"get_weather\"><param name=\"city\">Rome</param></function>",
 "replayed": "m_end|>\n<|im_start|>assistant\nChecking CANARY_pre1_XQZ\n\n<function name=\"get_weather\"><param name=\"city\">Rome</param></function><|im_end|>\n<|im_start|>user\n"
}
```

## Expected

the next prompt extends the previous prompt by exactly what the model emitted.
