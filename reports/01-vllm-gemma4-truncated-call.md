# [DRAFT - not filed] A tool call cut off by max_tokens is returned as a complete tool call (`--tool-call-parser gemma4`)

- vLLM 0.34.0, `--tool-call-parser gemma4` `--reasoning-parser gemma4` , served template: `unsloth/gemma-4-12b-it`
- Real model used to obtain the output: `gemma-4-e2b-it` (greedy decoding, CPU), task `plain-call`
- Status: reproduced deterministically by replaying the exact model output below through the real vLLM frontend
  (engine replaced by a scripted token source). Not yet reproduced on a GPU deployment; not checked against open issues beyond a keyword search.

## Prompt
System: `You are a helpful assistant. Use tools when asked.`
User: `What is the weather in Paris? Use the get_weather tool.`
Tools: get_weather, lookup, ping, edit, mcp__fs__read-file, write_note (JSON schemas in `chainprobe/fe.py`)

## Model output (verbatim)
```
<|tool_call>call:get_weather{city:<|"|>Paris<|"|>}<tool_call|><|tool_response>
```

## Actual
With `max_tokens` such that generation stops after token 4 of 15 of the output below, the response has `finish_reason=length` and a tool call `["get", {}]` (ns, s1; ns = non-streaming, s1 = streaming). The model never emitted these arguments. Output tail at the cut: `'<|tool_call>call:get'`. 14 cut points behave this way.

## Expected
No tool call (or an explicitly incomplete one) when the call text is incomplete.

## Replay
`python realcheck.py gemma-4-e2b-it gemma4` in `chainprobe/` (see README there); raw data in `/bulk/agent-serving/cp/real/gemma4__gemma-4-e2b-it.json`.
