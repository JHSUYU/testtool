# gemma4: part of the request never reaches the model (tool.content)

- **Component**: vLLM frontend, model format — `gemma4` (vLLM 0.34.0)
- **Invariant violated**: CARRY: everything in a request reaches the model's prompt
- **Seen on**: 1 model format(s) (gemma4); topologies switch; dialects chat, responses; streaming only; 69 violating checks
- **Status**: not filed by us; upstream search: not checked for this finding

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one agents@responses switch deepseekv31 gemma4 --stream --only=tool-error
```

Scenario: one of two parallel tools raises; a second user turn follows.

Scenarios in which it shows: rich-then-more, tool-error.

## Observed (one violating check)

```json
{
 "scenario": "tool-error",
 "kind": "render:not-rendered",
 "agent": "P",
 "turn": "1",
 "backend": "gemma4",
 "where": "tool.content",
 "canary": "CANARY_resd9b3fcc1_XQZ"
}
```

## Expected

everything in a request reaches the model's prompt.
