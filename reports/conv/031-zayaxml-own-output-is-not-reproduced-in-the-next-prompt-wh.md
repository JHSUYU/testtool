# zayaxml: own output is not reproduced in the next prompt (whitespace)

- **Component**: vLLM frontend, model format — `zayaxml` (vLLM 0.34.0)
- **Invariant violated**: CLOSURE: the next prompt extends the previous prompt by exactly what the model emitted
- **Seen on**: 1 model format(s) (zayaxml); topologies single, switch, tool; dialects anthropic, chat; streaming and non-streaming; 384 violating checks
- **Status**: not filed by us; upstream search: not checked for this finding

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one echo@anthropic single zayaxml zayaxml --only=long-loop
```

Scenario: nine rounds in one user turn: parallel calls, typed arguments, text next to a call, reasoning, a repeated call.

Scenarios in which it shows: delegate, helper-engine-error, helper-truncated, long-loop, reasoning-only-turn, rich-then-more, three-turns, tool-error.

## Observed (one violating check)

```json
{
 "scenario": "long-loop",
 "kind": "closure:whitespace",
 "agent": "P",
 "turn": "0",
 "backend": "zayaxml",
 "at": "20",
 "emitted": "<|im_start|>assistant\n<think>\nthink CANARY_r1_XQZ\n</think>\n\n<zyphra_tool_call>\n<function=lookup>\n<parameter=query>\ny CANARY_argB_XQZ\n</parameter>\n</fu",
 "replayed": "<|im_start|>assistant\n<think>\nthink CANARY_r1_XQZ\n\n</think>\n\n<zyphra_tool_call>\n<function=lookup>\n<parameter=query>\ny CANARY_argB_XQZ\n</parameter>\n</f"
}
```

## Expected

the next prompt extends the previous prompt by exactly what the model emitted.
