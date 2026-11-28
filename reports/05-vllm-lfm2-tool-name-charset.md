# [DRAFT - not filed] Model output is mis-parsed (tool-name-charset) (`--tool-call-parser lfm2`)

- vLLM 0.34.0, `--tool-call-parser lfm2` , served template: `LiquidAI/LFM2-1.2B`
- Real model used to obtain the output: `LFM2-1.2B` (greedy decoding, CPU), task `tool-name-charset`
- Status: reproduced deterministically by replaying the exact model output below through the real vLLM frontend
  (engine replaced by a scripted token source). Not yet reproduced on a GPU deployment; not checked against open issues beyond a keyword search.

## Prompt
System: `You are a helpful assistant. Use tools when asked.`
User: `Read the file /etc/hosts using the mcp__fs__read-file tool.`
Tools: get_weather, lookup, ping, edit, mcp__fs__read-file, write_note (JSON schemas in `chainprobe/fe.py`)

## Model output (verbatim)
```
<|tool_call_start|>[mcp__fs__read-file(path="/etc/hosts")]<|tool_call_end|>
```

## Actual
The model's output contains the requested payload verbatim, but the non-streaming response is calls=`[]` content=`'<|tool_call_start|>[mcp__fs__read-file(path="/etc/hosts")]<|tool_call_end|>'`.

## Expected
The tool call with the argument exactly as the model wrote it.

## Replay
`python realcheck.py LFM2-1.2B lfm2` in `chainprobe/` (see README there); raw data in `/bulk/agent-serving/cp/real/lfm2__LFM2-1.2B.json`.
