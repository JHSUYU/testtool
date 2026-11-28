# camel: stored history is not the log of the server's answers (assistant-turn-missing)

- **Component**: agent framework / SDK — `camel` 0.2.90
- **Invariant violated**: LOG: the history a client sends is the log of what the server answered
- **Seen on**: 3 model format(s) (deepseekv31, minimaxm2, qwen3); topologies single, switch, tool; dialects chat; streaming only; 54 violating checks
- **Status**: not filed by us; upstream search: **not-found** — https://github.com/camel-ai/camel/issues/4366

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one camel single deepseekv31 deepseekv31 --stream --only=fault-truncated-call
```

Scenario: the second model call of the first user turn is cut by the token limit in the middle of a tool call (finish_reason=length); a second user turn follows.

Scenarios in which it shows: empty-turn, fault-truncated-call.

## Observed (one violating check)

```json
{
 "scenario": "fault-truncated-call",
 "kind": "log:assistant-turn-missing",
 "agent": "P",
 "turn": "1",
 "have": "1",
 "expect": "2"
}
```

## Expected

the history a client sends is the log of what the server answered.
