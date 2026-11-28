# crewai: text that the model wrote next to a tool call is dropped from the history

- **Component**: agent framework / SDK — `crewai` 1.15.45
- **Invariant violated**: CLOSURE: the next prompt extends the previous prompt by exactly what the model emitted; LOG: the history a client sends is the log of what the server answered
- **Seen on**: 9 model format(s) (deepseekv31, gemma4, glm45, granite4, kimik2, lfm2, minimaxm2, qwen3, qwen3coder); topologies single, switch, tool; dialects chat; streaming and non-streaming; 1663 violating checks
- **Status**: not filed by us; upstream search: **not-found** — 

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one crewai single deepseekv31 deepseekv31 --only=long-loop
```

Scenario: nine rounds in one user turn: parallel calls, typed arguments, text next to a call, reasoning, a repeated call.

Scenarios in which it shows: delegate, long-loop, rich-then-more, three-turns.

## Observed (one violating check)

```json
{
 "scenario": "long-loop",
 "kind": "log:content-lost",
 "agent": "P",
 "turn": "0",
 "canary": "CANARY_pre1_XQZ"
}
```

## Expected

the next prompt extends the previous prompt by exactly what the model emitted; the history a client sends is the log of what the server answered.
