# llama33: rejects a history that clients built from server answers: This model only supports single tool-calls at once!

- **Component**: vLLM frontend, model format (acceptance of histories) — `llama33` (vLLM 0.34.0)
- **Invariant violated**: ACCEPT: a history that the system produced is not refused
- **Seen on**: 1 model format(s) (llama33); topologies fallback, handoff, switch; dialects anthropic, chat, responses; streaming and non-streaming; 543 violating checks
- **Status**: not filed by us; upstream search: **related** — https://github.com/vllm-project/vllm/issues/9451, https://github.com/vllm-project/vllm/issues/13978, https://github.com/vllm-project/vllm/issues/25108

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one adk switch hermes3 llama33 --only=rich-then-more
```

Scenario: a rich first user turn (parallel calls, text next to a call) followed by two more.

Scenarios in which it shows: fallback-first-call, fallback-rich-history, handoff, rich-then-more, tool-error.

## Observed (one violating check)

```json
{
 "scenario": "rich-then-more",
 "kind": "rejected",
 "turn": "1",
 "backend": "llama33",
 "agent": "P",
 "status": "400",
 "after_fault": "False",
 "msg": "{\"error\":{\"message\":\"This model only supports single tool-calls at once!\",\"type\":\"BadRequestError\",\"param\":null,\"code\":400}}"
}
```

## Expected

a history that the system produced is not refused.

## What the upstream tracker already says

> Even if I wanted to do a posterior call to the model using the three tool calls at the same time, it will complain with an error of: ... 'This model only supports single tool-calls at once!'
> Once #26233 merges, parallel_tool_calls=False will work with vLLM

Closest match of the vLLM group. #9451 (2024-10, 22 comments) quotes the same 400 for a history with several tool calls in one assistant turn, there produced by the Llama server itself. It was filed as a feature request (honour parallel_tool_calls) and closed as completed on 2025-11-25 after #26233 made parallel_tool_calls=false cut the answer to one call. The template check itself was never changed, and that mitigation does not cover the trigger measured here, a history whose two-call turn came from another backend; vllm 0.34.0 still answers 400. #13978 (same template line, trigger tool_calls
