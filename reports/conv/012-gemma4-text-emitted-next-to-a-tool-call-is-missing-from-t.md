# gemma4: text emitted next to a tool call is missing from the next prompt

- **Component**: vLLM frontend, model format — `gemma4` (vLLM 0.34.0)
- **Invariant violated**: CLOSURE: the next prompt extends the previous prompt by exactly what the model emitted
- **Seen on**: 1 model format(s) (gemma4); topologies single, tool; dialects anthropic, chat, responses; streaming only; 122 violating checks
- **Status**: not filed by us; upstream search: not checked for this finding

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one adk single gemma4 gemma4 --stream --only=long-loop
```

Scenario: nine rounds in one user turn: parallel calls, typed arguments, text next to a call, reasoning, a repeated call.

Scenarios in which it shows: long-loop.

## Observed (one violating check)

```json
{
 "scenario": "long-loop",
 "kind": "closure:respelled",
 "agent": "P",
 "turn": "0",
 "backend": "gemma4",
 "at": "61",
 "emitted": "|tool_call>call:get_weather{city:<|\"|>Rome<|\"|>}<tool_call|>Checking CANARY_pre1_XQZ<|tool_response>",
 "replayed": "|tool_call>call:get_weather{city:<|\"|>Rome<|\"|>}<tool_call|><|tool_response>response:get_weather{value:<|\"|>{\"result\": \"get_weather ok CANARY_res77bab029_XQZ\"}<"
}
```

## Expected

the next prompt extends the previous prompt by exactly what the model emitted.
