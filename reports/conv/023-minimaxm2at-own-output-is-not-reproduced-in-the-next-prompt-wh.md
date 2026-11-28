# minimaxm2at: own output is not reproduced in the next prompt (whitespace)

- **Component**: vLLM frontend, model format — `minimaxm2at` (vLLM 0.34.0)
- **Invariant violated**: CLOSURE: the next prompt extends the previous prompt by exactly what the model emitted
- **Seen on**: 1 model format(s) (minimaxm2at); topologies single, switch, tool; dialects anthropic, chat, responses; non-streaming only; 406 violating checks
- **Status**: not filed by us; upstream search: not checked for this finding

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one echo@anthropic single minimaxm2at minimaxm2at --only=long-loop
```

Scenario: nine rounds in one user turn: parallel calls, typed arguments, text next to a call, reasoning, a repeated call.

Scenarios in which it shows: delegate, delegate-parallel, empty-turn, fault-engine-error, fault-truncated-call, helper-empty, helper-engine-error, helper-truncated, long-loop, rich-then-more, three-turns, tool-error.

## Observed (one violating check)

```json
{
 "scenario": "long-loop",
 "kind": "closure:whitespace",
 "agent": "P",
 "turn": "0",
 "backend": "minimaxm2at",
 "at": "0",
 "emitted": "ARY_u1_XQZ[e~[\n]~b]ai\n<think>\n\n<minimax:tool_call>\n<invoke name=\"get_weather\">\n<parameter name=\"city\">Paris</parameter>\n</invoke>\n",
 "replayed": "ARY_u1_XQZ[e~[\n]~b]ai\n<think>\n<minimax:tool_call>\n<invoke name=\"get_weather\">\n<parameter name=\"city\">Paris</parameter>\n</invoke>\n<"
}
```

## Expected

the next prompt extends the previous prompt by exactly what the model emitted.
