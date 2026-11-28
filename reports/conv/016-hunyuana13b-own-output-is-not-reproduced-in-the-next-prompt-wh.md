# hunyuana13b: own output is not reproduced in the next prompt (whitespace)

- **Component**: vLLM frontend, model format — `hunyuana13b` (vLLM 0.34.0)
- **Invariant violated**: CLOSURE: the next prompt extends the previous prompt by exactly what the model emitted
- **Seen on**: 1 model format(s) (hunyuana13b); topologies single, switch, tool; dialects anthropic, chat, responses; non-streaming only; 106 violating checks
- **Status**: not filed by us; upstream search: not checked for this finding

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one echo@anthropic single hunyuana13b hunyuana13b --only=three-turns
```

Scenario: three user turns on one session.

Scenarios in which it shows: delegate, helper-engine-error, helper-truncated, rich-then-more, three-turns, tool-error.

## Observed (one violating check)

```json
{
 "scenario": "three-turns",
 "kind": "closure:whitespace",
 "agent": "P",
 "turn": "1",
 "backend": "hunyuana13b",
 "at": "3",
 "emitted": "XQZ</tool_response><|extra_0|>助手：done CANARY_f1_XQZ",
 "replayed": "XQZ</tool_response><|extra_0|>助手：助手：done CANARY_f1_XQZ<|eos|>用户：second CANARY_u2_XQZ<|extra_0|>"
}
```

## Expected

the next prompt extends the previous prompt by exactly what the model emitted.
