# responses: rejects: No tool calls but found tool output

- **Component**: vLLM frontend, API endpoint — `responses` (vLLM 0.34.0)
- **Invariant violated**: ACCEPT: a history that the system produced is not refused
- **Seen on**: 1 model format(s) (deepseekv32); topologies switch; dialects responses; streaming only; 3 violating checks
- **Status**: not filed by us; upstream search: **related** — https://github.com/vllm-project/vllm/issues/58647, https://github.com/vllm-project/vllm/pull/66383

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one echo@responses switch deepseekv31 deepseekv32 --stream --only=tool-error
```

Scenario: one of two parallel tools raises; a second user turn follows.

Scenarios in which it shows: rich-then-more, tool-error.

## Observed (one violating check)

```json
{
 "scenario": "tool-error",
 "kind": "rejected",
 "turn": "1",
 "backend": "deepseekv32",
 "agent": "P",
 "status": "400",
 "after_fault": "True",
 "msg": "{\"error\":{\"message\":\"No tool calls but found tool output\",\"type\":\"BadRequestError\",\"param\":null,\"code\":400}}"
}
```

## Expected

a history that the system produced is not refused.

## What the upstream tracker already says

> 400 on Qwen3.5/3.6/3.8 (`Unexpected item type in content`) and DeepSeek-V3.2 (`No tool calls but found tool output`)
> non-Harmony Responses, batched chat and Anthropic Messages let the same input through

The error string appears once in the tracker: RFC #58647 (open), row 7, where the /v1/messages (Anthropic) adapter produces an extra tool message and the DeepSeek-V3.2 encoder rejects it. That is another endpoint and another cause. Open PR #66383 wants every surface, /v1/responses included, to reject tool results without a matching call before rendering. No issue reports /v1/responses turning a history made of its own output items into one that the DeepSeek-V3.2 encoder rejects (searched: the quoted string, 'DeepSeek V3.2 responses tool output', 'deepseek v3.2 found tool output').
