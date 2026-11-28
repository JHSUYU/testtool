# deepseekv41: own output is not reproduced in the next prompt (whitespace)

- **Component**: vLLM frontend, model format — `deepseekv41` (vLLM 0.34.0)
- **Invariant violated**: CLOSURE: the next prompt extends the previous prompt by exactly what the model emitted
- **Seen on**: 1 model format(s) (deepseekv41); topologies single, switch, tool; dialects anthropic, chat, responses; streaming and non-streaming; 48 violating checks
- **Status**: not filed by us; upstream search: not checked for this finding

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one echo@anthropic single deepseekv41 deepseekv41 --only=long-loop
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
 "backend": "deepseekv41",
 "at": "34",
 "emitted": "esult><｜Assistant｜><think></think>Checking CANARY_pre1_XQZ\n\n<｜DSML｜ calls>\n<｜DSML｜ invoke name=\"get_weather\">\n<｜DSML｜ parameter name=\"city\" string=\"true\">Rome</",
 "replayed": "esult><｜Assistant｜><think></think>Checking CANARY_pre1_XQZ\n\n\n\n<｜DSML｜ calls>\n<｜DSML｜ invoke name=\"get_weather\">\n<｜DSML｜ parameter name=\"city\" string=\"true\">Rome"
}
```

## Expected

the next prompt extends the previous prompt by exactly what the model emitted.
