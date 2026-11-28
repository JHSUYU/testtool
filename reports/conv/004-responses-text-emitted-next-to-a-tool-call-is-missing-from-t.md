# responses: text emitted next to a tool call is missing from the next prompt

- **Component**: vLLM frontend, API endpoint — `responses` (vLLM 0.34.0)
- **Invariant violated**: CLOSURE: the next prompt extends the previous prompt by exactly what the model emitted
- **Seen on**: 1 model format(s) (laguna); topologies single, tool; dialects responses; streaming only; 5 violating checks
- **Status**: not filed by us; upstream search: **related** — https://github.com/vllm-project/vllm/issues/37167, https://github.com/vllm-project/vllm/pull/40981

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one echo@responses single laguna laguna --stream --only=long-loop
```

Scenario: nine rounds in one user turn: parallel calls, typed arguments, text next to a call, reasoning, a repeated call.

Scenarios in which it shows: delegate-parallel, long-loop.

## Observed (one violating check)

```json
{
 "scenario": "long-loop",
 "kind": "closure:respelled",
 "agent": "P",
 "turn": "0",
 "backend": "laguna",
 "at": "90",
 "emitted": "ey>city</arg_key>\n<arg_value>Oslo</arg_value>\n</tool_call>\n<tool_call>lookup\n<arg_key>query</arg_key>\n<arg_value>q1 CANARY_argA_XQZ</arg_value>\n</tool_call>\n",
 "replayed": "ey>city</arg_key>\n<arg_value>Oslo</arg_value>\n</tool_call>\n</assistant>\n<assistant>\n</think>\n<tool_call>lookup\n<arg_key>query</arg_key>\n<arg_value>q1 CANARY_arg"
}
```

## Expected

the next prompt extends the previous prompt by exactly what the model emitted.

## What the upstream tracker already says

> Most often, e.g., after 5 to 15 successful tool calls, a final message is generated that ends the agent turn prematurely
> regular tool call items and/or normal content messages remain separated

Same reference as finding 1: #37167 is about text and tool calls of one turn being rendered as separate assistant messages by /v1/responses. It does not report text that disappears from the prompt, and 0.34.0 already contains merge logic. No issue found for text lost next to a function call (searched: 'responses API assistant text before function_call dropped next turn', 'responses assistant content tool call separate assistant message', 'responses API function_call history text dropped'). Nearby but different: #43244 (previous_response_id drops function_call items from the stored context, ope
