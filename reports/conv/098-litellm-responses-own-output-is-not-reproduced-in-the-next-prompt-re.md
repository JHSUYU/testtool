# litellm/responses: own output is not reproduced in the next prompt (re-spelled)

- **Component**: LiteLLM gateway — `litellm/responses` (vLLM 0.34.0)
- **Invariant violated**: CLOSURE: the next prompt extends the previous prompt by exactly what the model emitted
- **Seen on**: 2 model format(s) (granite4, qwen3coder); topologies fallback, single, switch, tool; dialects responses+gw; streaming only; 11 violating checks
- **Status**: not filed by us; upstream search: **related** — https://github.com/BerriAI/litellm/issues/53159, https://github.com/BerriAI/litellm/issues/23105, https://github.com/BerriAI/litellm/pull/23116

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one echo@responses+gw fallback granite4 gemma4 --stream --only=fallback-rich-history
```

Scenario: fallback-rich-history.

Scenarios in which it shows: fallback-rich-history, rich-then-more.

## Observed (one violating check)

```json
{
 "scenario": "fallback-rich-history",
 "kind": "closure:respelled",
 "agent": "P",
 "turn": "0",
 "backend": "granite4",
 "at": "25",
 "emitted": "role|>assistant<|end_of_role|>Checking CANARY_pre1_XQZ\n<tool_call>\n{\"name\": \"get_weather\", \"arguments\": {\"city\": \"Oslo\"}}\n</tool_call>\n<tool_call>\n{\"name\":",
 "replayed": "role|>assistant<|end_of_role|>Checking CANARY_pre1_XQZ\n\n<tool_call>\n{\"name\": \"get_weather\", \"arguments\": {\"city\": \"Oslo\"}}\n</tool_call><|end_of_text|>\n<|st"
}
```

## Expected

the next prompt extends the previous prompt by exactly what the model emitted.

## What the upstream tracker already says

> some responses with 2 or more parallel tool calls reach the client with tool-call ids and names, but with no arguments
> Multi-turn tool calling through the Responses API (/v1/responses) fails ... The failure occurs on the 2nd+ tool call turn

Both references are about parallel function calls on LiteLLM's Responses paths, but on the translation bridges: #53159 (closed as completed 2026-11) is the chat-completions-over-Responses bridge losing arguments of streamed parallel calls; #23105 (closed, fixed by #23116 in 2026-03) is the Responses-to-chat bridge not merging parallel function_call items into one assistant message. The configuration measured here uses the native hosted_vllm Responses route (llms/hosted_vllm/responses/transformation.py forwards to the server's /v1/responses) in streaming mode, and no issue describes that route 
