# openaiagentsjs: cut-off tool-call markup is returned as the final answer

- **Component**: agent framework / SDK — `openaiagentsjs` 0.22.0
- **Invariant violated**: END: a user turn ends with the model's final answer, after the scripted model calls
- **Seen on**: 5 model format(s) (granite4, hermes3, lfm2, llama33, qwen3); topologies single, switch, tool; dialects chat; non-streaming only; 41 violating checks
- **Status**: not filed by us; upstream search: not checked for this finding
- **Real model output**: reproduced with the output of real models cut by a real token limit, on formats granite4, hermes3, lfm2 (`python -m conv.realcut`; exact prompt, exact tokens)

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one openaiagentsjs single granite4 granite4 --only=fault-truncated-call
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
 "out": "<tool_call>\n{\"name\": \"get_weather\", \"arguments\": {\"city\": \""
}
```

## Expected

a user turn ends with the model's final answer, after the scripted model calls.
