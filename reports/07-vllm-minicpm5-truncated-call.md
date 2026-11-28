# [DRAFT - not filed] A tool call cut off by max_tokens is returned as a complete tool call (`--tool-call-parser minicpm5`)

- vLLM 0.34.0, `--tool-call-parser minicpm5` , served template: `openbmb/MiniCPM5-1B`
- Real model used to obtain the output: `MiniCPM5-1B` (greedy decoding, CPU), task `plain-call`
- Status: reproduced deterministically by replaying the exact model output below through the real vLLM frontend
  (engine replaced by a scripted token source). Not yet reproduced on a GPU deployment; not checked against open issues beyond a keyword search.

## Prompt
System: `You are a helpful assistant. Use tools when asked.`
User: `What is the weather in Paris? Use the get_weather tool.`
Tools: get_weather, lookup, ping, edit, mcp__fs__read-file, write_note (JSON schemas in `chainprobe/fe.py`)

## Model output (verbatim)
```
<think>
The user wants to know the weather in Paris and has requested to use the get_weather tool. I should call the get_weather function with the city parameter set to Paris.
</think>

I need to call the get_weather function to retrieve the weather information for Paris.
<function name="get_weather"><param name="city">Paris</param></function>
```

## Actual
With `max_tokens` such that generation stops after token 64 of 72 of the output below, the response has `finish_reason=length` and a tool call `["get_weather", {}]` (s1; ns = non-streaming, s1 = streaming). The model never emitted these arguments. Output tail at the cut: `'weather information for Paris.\n<function name="get_weather">'`. 1 cut points behave this way.

## Expected
No tool call (or an explicitly incomplete one) when the call text is incomplete.

## Replay
`python realcheck.py MiniCPM5-1B minicpm5` in `chainprobe/` (see README there); raw data in `/bulk/agent-serving/cp/real/minicpm5__MiniCPM5-1B.json`.
