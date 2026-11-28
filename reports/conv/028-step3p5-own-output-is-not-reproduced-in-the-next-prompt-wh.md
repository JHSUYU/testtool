# step3p5: own output is not reproduced in the next prompt (whitespace)

- **Component**: vLLM frontend, model format — `step3p5` (vLLM 0.34.0)
- **Invariant violated**: CLOSURE: the next prompt extends the previous prompt by exactly what the model emitted
- **Seen on**: 1 model format(s) (step3p5); topologies single, switch, tool; dialects anthropic, chat, responses; streaming only; 33 violating checks
- **Status**: not filed by us; upstream search: not checked for this finding

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one echo@anthropic single step3p5 step3p5 --stream --only=long-loop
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
 "backend": "step3p5",
 "at": "10",
 "emitted": "<|im_start|>assistant\n<think>\n\n</think>\nChecking CANARY_pre1_XQZ<tool_call>\n<function=get_weather>\n<parameter=city>\nRome\n</parameter>\n</func",
 "replayed": "<|im_start|>assistant\n<think>\n\n</think>\n\nChecking CANARY_pre1_XQZ<tool_call>\n<function=get_weather>\n<parameter=city>\nRome\n</parameter>\n</fun"
}
```

## Expected

the next prompt extends the previous prompt by exactly what the model emitted.
