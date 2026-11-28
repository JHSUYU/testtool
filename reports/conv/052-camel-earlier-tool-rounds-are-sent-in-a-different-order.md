# camel: earlier tool rounds are sent in a different order than they happened

- **Component**: agent framework / SDK — `camel` 0.2.90
- **Invariant violated**: CLOSURE: the next prompt extends the previous prompt by exactly what the model emitted; LOG: the history a client sends is the log of what the server answered
- **Seen on**: 11 model format(s) (deepseekv31, gemma4, glm45, granite4, hermes3, kimik2, lfm2, llama33, minimaxm2, qwen3, qwen3coder); topologies single, switch, tool; dialects chat; streaming and non-streaming; 8515 violating checks
- **Status**: not filed by us; upstream search: **reported-open** — https://github.com/camel-ai/camel/issues/4340, https://github.com/camel-ai/camel/pull/4342

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one camel single deepseekv31 deepseekv31 --only=three-turns
```

Scenario: three user turns on one session.

Scenarios in which it shows: delegate, empty-turn, fault-truncated-call, long-loop, reasoning-only-turn, rich-then-more, three-turns.

## Observed (one violating check)

```json
{
 "scenario": "three-turns",
 "kind": "log:tool-calls-changed",
 "agent": "P",
 "turn": "2",
 "got": "[]",
 "expect": "['ping']"
}
```

## Expected

the next prompt extends the previous prompt by exactly what the model emitted; the history a client sends is the log of what the server answered.

## What the upstream tracker already says

> preprocess_messages reorders multi-round tool history.
> That splices the turn's answer between tool round 1 and round 2, and round 2 then follows the answer it produced.

Exact match, filed 2026-09-18 against master 8c791b7 and still open: the flush gate in BaseModelBackend.preprocess_messages (camel/models/base_model.py) emits only one buffered assistant tool_calls message before a plain message, so later tool rounds of a turn land behind the turn's final answer on every backend. Fix PR #4342 is open. The installed camel-ai 0.2.90 shows the defect.
