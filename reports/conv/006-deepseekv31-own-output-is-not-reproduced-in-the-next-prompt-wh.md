# deepseekv31: own output is not reproduced in the next prompt (whitespace)

- **Component**: vLLM frontend, model format — `deepseekv31` (vLLM 0.34.0)
- **Invariant violated**: CLOSURE: the next prompt extends the previous prompt by exactly what the model emitted
- **Seen on**: 1 model format(s) (deepseekv31); topologies fallback, single, switch, tool; dialects anthropic, chat, responses; streaming and non-streaming; 2688 violating checks
- **Status**: not filed by us; upstream search: not checked for this finding

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one adk single deepseekv31 deepseekv31 --only=three-turns
```

Scenario: three user turns on one session.

Scenarios in which it shows: delegate, fallback-first-call, fallback-mid-loop, fallback-rich-history, fault-truncated-call, helper-engine-error, helper-truncated, long-loop, rich-then-more, three-turns, tool-error.

## Observed (one violating check)

```json
{
 "scenario": "three-turns",
 "kind": "closure:whitespace",
 "agent": "P",
 "turn": "1",
 "backend": "deepseekv31",
 "at": "6",
 "emitted": "3fcc1_XQZ\"}<｜tool▁output▁end｜>      done CANARY_f1_XQZ",
 "replayed": "3fcc1_XQZ\"}<｜tool▁output▁end｜>            done CANARY_f1_XQZ<｜end▁of▁sentence｜><｜User｜>second CANARY_u2_XQZ  <｜Assistant｜>    </think>"
}
```

## Expected

the next prompt extends the previous prompt by exactly what the model emitted.
