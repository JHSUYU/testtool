# [DRAFT - not filed] Streaming returns different tool calls than non-streaming for the same model output (`--tool-call-parser xlam`)

- vLLM 0.34.0, `--tool-call-parser xlam` , served template: `Salesforce/Llama-xLAM-2-8b-fc-r`
- Real model used to obtain the output: `xLAM-2-3b-fc-r` (greedy decoding, CPU), task `plain-call`
- Status: reproduced deterministically by replaying the exact model output below through the real vLLM frontend
  (engine replaced by a scripted token source). Not yet reproduced on a GPU deployment; not checked against open issues beyond a keyword search.

## Prompt
System: `You are a helpful assistant. Use tools when asked.`
User: `What is the weather in Paris? Use the get_weather tool.`
Tools: get_weather, lookup, ping, edit, mcp__fs__read-file, write_note (JSON schemas in `chainprobe/fe.py`)

## Model output (verbatim)
```
[{"name": "get_weather", "arguments": {"city": "Paris"}}]
```

## Actual
Non-streaming: `[["get_weather", {"city": "Paris"}]]`. Streaming when the engine delivers tokens in batches (`s2`; s<N> = N tokens per step, sall = whole output in one step): `[["get_weather", ["<<unparseable>>", "{\"city\": \"Paris\"}{\"city\": \"Paris\"}"]]]`. Affected batchings: ['s2', 's3', 's5', 's8', 'sr1', 'sr2', 'sr3'].

## Expected
The same tool calls regardless of how tokens are batched into deltas.

## Replay
`python realcheck.py xLAM-2-3b-fc-r xlam` in `chainprobe/` (see README there); raw data in `/bulk/agent-serving/cp/real/xlam__xLAM-2-3b-fc-r.json`.
