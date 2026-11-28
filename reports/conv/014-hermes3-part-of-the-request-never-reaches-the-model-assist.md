# hermes3: part of the request never reaches the model (assistant.content)

- **Component**: vLLM frontend, model format — `hermes3` (vLLM 0.34.0)
- **Invariant violated**: CARRY: everything in a request reaches the model's prompt
- **Seen on**: 1 model format(s) (hermes3); topologies fallback, switch; dialects anthropic, chat, responses; streaming and non-streaming; 588 violating checks
- **Status**: not filed by us; upstream search: not checked for this finding

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one adk switch glm45 hermes3 --only=rich-then-more
```

Scenario: a rich first user turn (parallel calls, text next to a call) followed by two more.

Scenarios in which it shows: fallback-rich-history, rich-then-more.

## Observed (one violating check)

```json
{
 "scenario": "rich-then-more",
 "kind": "render:not-rendered",
 "agent": "P",
 "turn": "1",
 "backend": "hermes3",
 "where": "assistant.content",
 "canary": "CANARY_pre1_XQZ"
}
```

## Expected

everything in a request reaches the model's prompt.
