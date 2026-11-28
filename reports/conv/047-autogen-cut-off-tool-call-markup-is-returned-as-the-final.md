# autogen: cut-off tool-call markup is returned as the final answer

- **Component**: agent framework / SDK — `autogen` 0.7.5
- **Invariant violated**: END: a user turn ends with the model's final answer, after the scripted model calls
- **Seen on**: 6 model format(s) (deepseekv31, granite4, hermes3, lfm2, llama33, qwen3); topologies single, single+compact, switch, tool; dialects chat; streaming and non-streaming; 64 violating checks
- **Status**: not filed by us; upstream search: **not-found** — 
- **Real model output**: reproduced with the output of real models cut by a real token limit, on formats granite4, hermes3, lfm2, qwen3 (`python -m conv.realcut`; exact prompt, exact tokens)

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one autogen single deepseekv31 deepseekv31 --only=fault-truncated-call
```

Scenario: the second model call of the first user turn is cut by the token limit in the middle of a tool call (finish_reason=length); a second user turn follows.

Scenarios in which it shows: fault-truncated-call.

## Observed (one violating check)

```json
{
 "scenario": "fault-truncated-call",
 "kind": "fault:returned-as-answer",
 "turn": "0",
 "fault": "truncation",
 "out": ""
}
```

## Expected

a user turn ends with the model's final answer, after the scripted model calls.
