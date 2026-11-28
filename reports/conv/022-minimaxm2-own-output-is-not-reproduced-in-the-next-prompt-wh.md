# minimaxm2: own output is not reproduced in the next prompt (whitespace)

- **Component**: vLLM frontend, model format — `minimaxm2` (vLLM 0.34.0)
- **Invariant violated**: CLOSURE: the next prompt extends the previous prompt by exactly what the model emitted
- **Seen on**: 1 model format(s) (minimaxm2); topologies fallback, single, switch, tool; dialects anthropic, chat, responses; streaming only; 176 violating checks
- **Status**: not filed by us; upstream search: not checked for this finding

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one adk single minimaxm2 minimaxm2 --stream --only=long-loop
```

Scenario: nine rounds in one user turn: parallel calls, typed arguments, text next to a call, reasoning, a repeated call.

Scenarios in which it shows: fallback-rich-history, long-loop, rich-then-more.

## Observed (one violating check)

```json
{
 "scenario": "long-loop",
 "kind": "closure:whitespace",
 "agent": "P",
 "turn": "0",
 "backend": "minimaxm2",
 "at": "12",
 "emitted": "/response>[e~[\n]~b]ai\n<think>\nt\n</think>\n\nChecking CANARY_pre1_XQZ\n<minimax:tool_call>\n<invoke name=\"get_weather\">\n<parameter name=\"city\">Rome",
 "replayed": "/response>[e~[\n]~b]ai\n<think>\nt\n</think>\n\n\n\nChecking CANARY_pre1_XQZ\n\n<minimax:tool_call>\n<invoke name=\"get_weather\">\n<parameter name=\"city\">R"
}
```

## Expected

the next prompt extends the previous prompt by exactly what the model emitted.
