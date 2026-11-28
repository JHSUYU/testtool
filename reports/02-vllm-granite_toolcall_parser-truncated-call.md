# [DRAFT - not filed] A tool call cut off by max_tokens is returned as a complete tool call (`--tool-call-parser granite_toolcall_parser`)

- vLLM 0.34.0, `--tool-call-parser granite_toolcall_parser` `--reasoning-parser granite_thinking_parser` , served template: `ibm-granite/granite-4.2-3b`
- Real model used to obtain the output: `granite-4.2-3b` (greedy decoding, CPU), task `plain-call`
- Status: reproduced deterministically by replaying the exact model output below through the real vLLM frontend
  (engine replaced by a scripted token source). Not yet reproduced on a GPU deployment; not checked against open issues beyond a keyword search.

## Prompt
System: `You are a helpful assistant. Use tools when asked.`
User: `What is the weather in Paris? Use the get_weather tool.`
Tools: get_weather, lookup, ping, edit, mcp__fs__read-file, write_note (JSON schemas in `chainprobe/fe.py`)

## Model output (verbatim)
```
The user asks: "What is the weather in Paris? Use the get_weather tool."

We need to call get_weather with city Paris. The tool requires parameters: city (string), unit (string). The unit is optional? The schema says unit is a string parameter, but not required? The required fields: city. So we can provide city: "Paris". For unit, maybe default? Usually unit could be "metric" or "imperial". The user didn't specify. We can choose a default like "metric". Or we can ask? But the instruction says use the get_weather tool. We'll call with city Paris and unit maybe "metric". Or we could omit unit; but the schema says unit is a property, but not required. Usually we can include unit; but if omitted, it's fine. I'll include unit: "metric". Or maybe we should ask? But the user explicitly says use get_weather tool, so we should call it.

Thus we will call get_weather with {"city": "Paris", "unit": "metric"} or maybe "imperial"? Usually metric is fine.

We'll do that.

We'll produce a tool call.
</think>
<tool_call>
<function=get_weather>
<parameter=city>
Paris
</parameter>
<parameter=
```

## Actual
With `max_tokens` such that generation stops after token 262 of 280 of the output below, the response has `finish_reason=length` and a tool call `["get_", {}]` (ns, s1; ns = non-streaming, s1 = streaming). The model never emitted these arguments. Output tail at the cut: `"'ll produce a tool call.\n</think>\n<tool_call>\n<function=get_"`. 18 cut points behave this way.

## Expected
No tool call (or an explicitly incomplete one) when the call text is incomplete.

## Replay
`python realcheck.py granite-4.2-3b granite42` in `chainprobe/` (see README there); raw data in `/bulk/agent-serving/cp/real/granite42__granite-4.2-3b.json`.
