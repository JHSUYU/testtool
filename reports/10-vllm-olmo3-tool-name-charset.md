# [DRAFT - not filed] Model output is mis-parsed (tool-name-charset) (`--tool-call-parser olmo3`)

- vLLM 0.34.0, `--tool-call-parser olmo3` , served template: `allenai/Olmo-3-7B-Instruct`
- Real model used to obtain the output: `Olmo-3-7B-Instruct` (greedy decoding, CPU), task `tool-name-charset`
- Status: reproduced deterministically by replaying the exact model output below through the real vLLM frontend
  (engine replaced by a scripted token source). Not yet reproduced on a GPU deployment; not checked against open issues beyond a keyword search.

## Prompt
System: `You are a helpful assistant. Use tools when asked.`
User: `Read the file /etc/hosts using the mcp__fs__read-file tool.`
Tools: get_weather, lookup, ping, edit, mcp__fs__read-file, write_note (JSON schemas in `chainprobe/fe.py`)

## Model output (verbatim)
```
<function_calls>mcp__fs__read-file(path="/etc/hosts")</function_calls>
```

## Actual
The model's output contains the requested payload verbatim, but the non-streaming response is calls=`[]` content=`'<function_calls>mcp__fs__read-file(path="/etc/hosts")</function_calls>'`.

## Expected
The tool call with the argument exactly as the model wrote it.

## Replay
`python realcheck.py Olmo-3-7B-Instruct olmo3` in `chainprobe/` (see README there); raw data in `/bulk/agent-serving/cp/real/olmo3__Olmo-3-7B-Instruct.json`.
