# museglimmer: part of the request never reaches the model (assistant.content)

- **Component**: vLLM frontend, model format — `museglimmer` (vLLM 0.34.0)
- **Invariant violated**: CARRY: everything in a request reaches the model's prompt
- **Seen on**: 1 model format(s) (museglimmer); topologies switch; dialects anthropic, chat, responses; streaming and non-streaming; 40 violating checks
- **Status**: not filed by us; upstream search: not checked for this finding

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one echo@anthropic switch minicpm5 museglimmer --stream --only=rich-then-more
```

Scenario: a rich first user turn (parallel calls, text next to a call) followed by two more.

Scenarios in which it shows: rich-then-more.

## Observed (one violating check)

```json
{
 "scenario": "rich-then-more",
 "kind": "render:not-rendered",
 "agent": "P",
 "turn": "1",
 "backend": "museglimmer",
 "where": "assistant.content",
 "canary": "CANARY_pre1_XQZ"
}
```

## Expected

everything in a request reaches the model's prompt.
