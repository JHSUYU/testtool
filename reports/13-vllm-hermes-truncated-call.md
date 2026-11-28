# [DRAFT - not filed] A tool call cut off by max_tokens is returned as a complete tool call (`--tool-call-parser hermes`)

- vLLM 0.34.0, `--tool-call-parser hermes` `--reasoning-parser qwen3` , served template: `Qwen/Qwen3-8B`
- Real model used to obtain the output: `Qwen3-8B` (greedy decoding, CPU), task `plain-call`
- Status: reproduced deterministically by replaying the exact model output below through the real vLLM frontend
  (engine replaced by a scripted token source). Not yet reproduced on a GPU deployment; not checked against open issues beyond a keyword search.

## Prompt
System: `You are a helpful assistant. Use tools when asked.`
User: `What is the weather in Paris? Use the get_weather tool.`
Tools: get_weather, lookup, ping, edit, mcp__fs__read-file, write_note (JSON schemas in `chainprobe/fe.py`)

## Model output (verbatim)
```
<think>
Okay, the user is asking for the weather in Paris and wants me to use the get_weather tool. Let me check the available functions. There's a get_weather function that requires the city and an optional unit. The user specified Paris, so I'll set the city parameter to "Paris". Since they didn't mention the unit, maybe I should default to Celsius or leave it out. Wait, the parameters show unit is optional. But the required field only has city. So I can call get_weather with just city: Paris. But maybe the user expects Celsius. Alternatively, maybe the function defaults to Celsius if not provided. I'll go with just the city parameter. So the tool call should be get_weather with city Paris. I don't need to include unit unless specified. Alright, that's the plan.
</think>

<tool_call>
{"name": "get_weather", "arguments": {"city": "Paris"}}
</tool_call>
```

## Actual
With `max_tokens` such that generation stops after token 177 of 187 of the output below, the response has `finish_reason=length` and a tool call `["get_weather", {}]` (s1; ns = non-streaming, s1 = streaming). The model never emitted these arguments. Output tail at the cut: `'at\'s the plan.\n</think>\n\n<tool_call>\n{"name": "get_weather",'`. 1 cut points behave this way.

## Expected
No tool call (or an explicitly incomplete one) when the call text is incomplete.

## Replay
`python realcheck.py Qwen/Qwen3-8B qwen3` in `chainprobe/` (see README there); raw data in `/bulk/agent-serving/cp/real/qwen3__Qwen3-8B.json`.
