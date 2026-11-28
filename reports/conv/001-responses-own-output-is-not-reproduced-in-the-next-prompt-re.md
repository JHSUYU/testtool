# responses: own output is not reproduced in the next prompt (re-spelled)

- **Component**: vLLM frontend, API endpoint — `responses` (vLLM 0.34.0)
- **Invariant violated**: CLOSURE: the next prompt extends the previous prompt by exactly what the model emitted
- **Seen on**: 2 model format(s) (kolibri1, laguna); topologies single, switch, tool; dialects responses; streaming only; 26 violating checks
- **Status**: not filed by us; upstream search: **related** — https://github.com/vllm-project/vllm/issues/37167, https://github.com/vllm-project/vllm/pull/40981

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one echo@responses single kolibri1 kolibri1 --stream --only=long-loop
```

Scenario: nine rounds in one user turn: parallel calls, typed arguments, text next to a call, reasoning, a repeated call.

Scenarios in which it shows: delegate-parallel, long-loop, rich-then-more, tool-error.

## Observed (one violating check)

```json
{
 "scenario": "long-loop",
 "kind": "closure:respelled",
 "agent": "P",
 "turn": "0",
 "backend": "kolibri1",
 "at": "19",
 "emitted": "m_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n<tool_call>\n{\"name\": \"get_weather\", \"arguments\": {\"city\": \"Oslo\"}}\n</tool_call>\n<tool_call>\n{\"name\":",
 "replayed": "m_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n\n<tool_call>\n{\"name\": \"get_weather\", \"arguments\": {\"city\": \"Oslo\"}}\n</tool_call><|im_end|>\n<|im_star"
}
```

## Expected

the next prompt extends the previous prompt by exactly what the model emitted.

## What the upstream tracker already says

> Keeping reasoning/content messages separate from tool calls (and thus individually rendered) leads to subtle issues
> content and tool calls each rendered separately in their own <|im_start|> <|im_end|> blocks

#37167 (2026-03) reports that the non-Harmony /v1/responses path rebuilt one assistant turn as several chat messages; a maintainer acknowledged it ('thanks for catching this bug!'), the issue was auto-closed as stale (not planned) on 2026-08-29 and fix PR #40981 was closed without merge on 2026-09-27. The installed vllm 0.34.0 nevertheless merges reasoning / text / function_call items into the previous assistant message (entrypoints/openai/responses/utils.py, _construct_message_from_response_item), so the general defect of #37167 is gone there. What the tool still sees (streaming only, two for
