# [DRAFT - not filed] Model output is mis-parsed (open-tag-in-arg) (`--tool-call-parser hermes`)

- vLLM 0.34.0, `--tool-call-parser hermes` `--reasoning-parser qwen3` , served template: `Qwen/Qwen3-8B`
- Real model used to obtain the output: `Qwen3-8B` (greedy decoding, CPU), task `open-tag-in-arg`
- Status: reproduced deterministically by replaying the exact model output below through the real vLLM frontend
  (engine replaced by a scripted token source). Not yet reproduced on a GPU deployment; not checked against open issues beyond a keyword search.

## Prompt
System: `You are a helpful assistant. Use tools when asked.`
User: `Save a note with exactly this text: A call starts with <tool_call> always.`
Tools: get_weather, lookup, ping, edit, mcp__fs__read-file, write_note (JSON schemas in `chainprobe/fe.py`)

## Model output (verbatim)
```
<think>
Okay, the user wants to save a note with exactly the text "A call starts with <tool_call> always." Let me check the available tools.

Looking at the functions, there's one called write_note that takes a text parameter. The description says it saves a note to disk. That's exactly what's needed here. The parameters require the text, which the user has provided. 

I need to make sure the text is included as is. The user specified "exactly this text," so I shouldn't add or remove anything. The function call should include the text parameter with the given string. 

No other functions seem relevant here. The other tools are for weather, lookup, ping, editing files, or reading files, which don't apply. So the correct tool is write_note with the provided text.
</think>

<tool_call>
{"name": "write_note", "arguments": {"text": "A call starts with <tool_call> always."}}
</tool_call>
```

## Actual
The model's output contains the requested payload verbatim, but the non-streaming response is calls=`[]` content=`'<tool_call> always." Let me check the available tools.\n\nLooking at the functions, there\'s one called write_note that takes a text parameter. The description say'`.

## Expected
The tool call with the argument exactly as the model wrote it.

## Replay
`python realcheck.py Qwen/Qwen3-8B qwen3` in `chainprobe/` (see README there); raw data in `/bulk/agent-serving/cp/real/qwen3__Qwen3-8B.json`.
