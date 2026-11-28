# [DRAFT - not filed] Model output is mis-parsed (open-tag-in-arg) (`--tool-call-parser granite4`)

- vLLM 0.34.0, `--tool-call-parser granite4` , served template: `ibm-granite/granite-4.0-h-small`
- Real model used to obtain the output: `granite-4.0-micro` (greedy decoding, CPU), task `open-tag-in-arg`
- Status: reproduced deterministically by replaying the exact model output below through the real vLLM frontend
  (engine replaced by a scripted token source). Not yet reproduced on a GPU deployment; not checked against open issues beyond a keyword search.

## Prompt
System: `You are a helpful assistant. Use tools when asked.`
User: `Save a note with exactly this text: A call starts with <tool_call> always.`
Tools: get_weather, lookup, ping, edit, mcp__fs__read-file, write_note (JSON schemas in `chainprobe/fe.py`)

## Model output (verbatim)
```
<tool_call>
{"name": "write_note", "arguments": {"text": "A call starts with <tool_call> always."}}
</tool_call>
```

## Actual
The model's output contains the requested payload verbatim, but the non-streaming response is calls=`[]` content=`'<tool_call>\n{"name": "write_note", "arguments": {"text": "A call starts with <tool_call> always."}}\n</tool_call>'`.

## Expected
The tool call with the argument exactly as the model wrote it.

## Replay
`python realcheck.py granite-4.0-micro granite4` in `chainprobe/` (see README there); raw data in `/bulk/agent-serving/cp/real/granite4__granite-4.0-micro.json`.
