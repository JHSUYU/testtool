# responses: rejects: Kimi KN tool messages need a resolvable tool name: carry `tool`/`name`

- **Component**: vLLM frontend, API endpoint — `responses` (vLLM 0.34.0)
- **Invariant violated**: ACCEPT: a history that the system produced is not refused
- **Seen on**: 1 model format(s) (kimik3); topologies switch; dialects responses; streaming only; 6 violating checks
- **Status**: not filed by us; upstream search: **related** — https://github.com/vllm-project/vllm/pull/68191, https://github.com/vllm-project/vllm/pull/50782, https://github.com/vllm-project/vllm/issues/50768

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one echo@responses switch laguna kimik3 --stream --only=three-turns
```

Scenario: three user turns on one session.

Scenarios in which it shows: empty-turn, rich-then-more, three-turns, tool-error.

## Observed (one violating check)

```json
{
 "scenario": "three-turns",
 "kind": "rejected",
 "turn": "1",
 "backend": "kimik3",
 "agent": "P",
 "status": "400",
 "after_fault": "False",
 "msg": "{\"error\":{\"message\":\"Kimi K3 tool messages need a resolvable tool name: carry `tool`/`name`, or match a preceding assistant tool_call by order.\",\"type\":\"BadRequ"
}
```

## Expected

a history that the system produced is not refused.

## What the upstream tracker already says

> A tool message that nothing can name returns 400 BadRequestError
> No existing issue describes this failure.

The exact error text only occurs in open PR #68191 (2026-11-17), which is about /v1/chat/completions in the Rust frontend: Kimi K3 tool results whose tool_call_id does not match and that carry no name used to give a 500; the PR resolves them by name or call order and makes the unresolvable case a 400. So the 400 is the intended answer there, and the PR does not mention /v1/responses, where function_call_output items never carry a tool name. #50768 / PR #50782 (open) concern Kimi tool-call ids across a Responses multi-turn round trip (Kimi K2 family), a neighbouring problem. Nobody reports a Re
