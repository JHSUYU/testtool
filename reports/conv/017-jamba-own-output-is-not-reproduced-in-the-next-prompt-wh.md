# jamba: own output is not reproduced in the next prompt (whitespace)

- **Component**: vLLM frontend, model format — `jamba` (vLLM 0.34.0)
- **Invariant violated**: CLOSURE: the next prompt extends the previous prompt by exactly what the model emitted
- **Seen on**: 1 model format(s) (jamba); topologies single, switch, tool; dialects anthropic, chat, responses; streaming and non-streaming; 615 violating checks
- **Status**: not filed by us; upstream search: not checked for this finding

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one echo@anthropic single jamba jamba --only=long-loop
```

Scenario: nine rounds in one user turn: parallel calls, typed arguments, text next to a call, reasoning, a repeated call.

Scenarios in which it shows: delegate, delegate-parallel, empty-turn, fault-engine-error, fault-truncated-call, helper-empty, helper-engine-error, helper-truncated, long-loop, reasoning-only-turn, rich-then-more, three-turns, tool-error.

## Observed (one violating check)

```json
{
 "scenario": "long-loop",
 "kind": "closure:whitespace",
 "agent": "P",
 "turn": "0",
 "backend": "jamba",
 "at": "1",
 "emitted": "XQZ<|eom|><|bom|><|assistant|> Checking CANARY_pre1_XQZ<tool_calls>[\n    {\"name\": \"get_weather\", \"arguments\": {\"city\": \"Rome\"}}\n]</",
 "replayed": "XQZ<|eom|><|bom|><|assistant|>  Checking CANARY_pre1_XQZ<tool_calls>[\n    {\"name\": \"get_weather\", \"arguments\": {\"city\": \"Rome\"}}\n]<"
}
```

## Expected

the next prompt extends the previous prompt by exactly what the model emitted.
