# kimik25: own output is not reproduced in the next prompt (whitespace)

- **Component**: vLLM frontend, model format — `kimik25` (vLLM 0.34.0)
- **Invariant violated**: CLOSURE: the next prompt extends the previous prompt by exactly what the model emitted
- **Seen on**: 1 model format(s) (kimik25); topologies single, switch, tool; dialects anthropic, chat, responses; streaming and non-streaming; 346 violating checks
- **Status**: not filed by us; upstream search: not checked for this finding

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one echo@anthropic single kimik25 kimik25 --only=long-loop
```

Scenario: nine rounds in one user turn: parallel calls, typed arguments, text next to a call, reasoning, a repeated call.

Scenarios in which it shows: delegate, helper-engine-error, helper-truncated, long-loop, rich-then-more, three-turns, tool-error.

## Observed (one violating check)

```json
{
 "scenario": "long-loop",
 "kind": "closure:whitespace",
 "agent": "P",
 "turn": "0",
 "backend": "kimik25",
 "at": "8",
 "emitted": ">assistant<|im_middle|><think></think>Checking CANARY_pre1_XQZ<|tool_calls_section_begin|><|tool_call_begin|>functions.get_weather:5<|tool",
 "replayed": ">assistant<|im_middle|><think></think> Checking CANARY_pre1_XQZ <|tool_calls_section_begin|><|tool_call_begin|>functions.get_weather:5<|to"
}
```

## Expected

the next prompt extends the previous prompt by exactly what the model emitted.
