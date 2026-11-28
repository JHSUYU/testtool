# agents: cut-off tool-call markup is returned as the final answer

- **Component**: agent framework / SDK — `agents` 0.25.0
- **Invariant violated**: END: a user turn ends with the model's final answer, after the scripted model calls
- **Seen on**: 5 model format(s) (granite4, hermes3, lfm2, llama33, qwen3); topologies handoff, single, single+compact, switch, tool; dialects chat; non-streaming only; 64 violating checks
- **Status**: not filed by us; upstream search: **related** — https://github.com/openai/openai-agents-python/issues/4510, https://github.com/openai/openai-agents-python/pull/4513, https://github.com/openai/openai-agents-python/issues/4885
- **Real model output**: reproduced with the output of real models cut by a real token limit, on formats granite4, hermes3, lfm2, qwen3 (`python -m conv.realcut`; exact prompt, exact tokens)

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one agents handoff granite4 gemma4 --only=fault-truncated-call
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

## What the upstream tracker already says

> openai-agents-python#4510, body: "`finish_reason` is read once for a `logger.debug` line and then discarded, so nothing downstream can recover it."
> openai-agents-python PR #4513, body: "A `finish_reason="length"` completion with no assistant text, tool call, or refusal raises a `ModelBehaviorError` instead of collapsing into an empty turn"

Reported and fixed only for the EMPTY truncated completion (#4510 closed completed by PR #4513, merged 2026-08-20; #4885 is the LiteLLM/AnyLLM twin). That fix is in the installed 0.25.0. A length-terminated reply that still has text is returned as final_output unchanged, and PR #4247 states 'Existing behavior remains unchanged for length-terminated text'. No issue asks for that case to be flagged. Searched: 'truncated final_output max_tokens', 'finish_reason length text final_output truncated', 'ModelResponse finish_reason', 'incomplete response max_output_tokens final output'.
