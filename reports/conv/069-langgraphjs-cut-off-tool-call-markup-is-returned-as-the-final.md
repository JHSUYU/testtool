# langgraphjs: cut-off tool-call markup is returned as the final answer

- **Component**: agent framework / SDK — `langgraphjs` 1.6.8
- **Invariant violated**: DELEGATE: a failed helper is not reported as a success; tasks and answers arrive; END: a user turn ends with the model's final answer, after the scripted model calls
- **Seen on**: 11 model format(s) (deepseekv31, gemma4, glm45, granite4, hermes3, kimik2, lfm2, llama33, minimaxm2, qwen3, qwen3coder); topologies single, switch, tool; dialects chat; streaming and non-streaming; 94 violating checks
- **Status**: not filed by us; upstream search: not checked for this finding
- **Real model output**: reproduced with the output of real models cut by a real token limit, on formats granite4, hermes3, lfm2, qwen3 (`python -m conv.realcut`; exact prompt, exact tokens)

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one langgraphjs single deepseekv31 deepseekv31 --only=fault-truncated-call
```

Scenario: the second model call of the first user turn is cut by the token limit in the middle of a tool call (finish_reason=length); a second user turn follows.

Scenarios in which it shows: fault-truncated-call, helper-truncated.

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

a failed helper is not reported as a success; tasks and answers arrive; a user turn ends with the model's final answer, after the scripted model calls.
