# [DRAFT - not filed] Streaming returns different tool calls than non-streaming for the same model output (`--tool-call-parser hermes`)

- vLLM 0.34.0, `--tool-call-parser hermes` `--reasoning-parser qwen3` , served template: `Qwen/Qwen3-8B`
- Real model used to obtain the output: `Qwen3-8B` (greedy decoding, CPU), task `close-tag-in-arg`
- Status: reproduced deterministically by replaying the exact model output below through the real vLLM frontend
  (engine replaced by a scripted token source). Not yet reproduced on a GPU deployment; not checked against open issues beyond a keyword search.

## Prompt
System: `You are a helpful assistant. Use tools when asked.`
User: `Save a note with exactly this text: Every call ends with </tool_call> and then stops.`
Tools: get_weather, lookup, ping, edit, mcp__fs__read-file, write_note (JSON schemas in `chainprobe/fe.py`)

## Model output (verbatim)
```
<think>
Okay, the user wants to save a note with exactly the text "Every call ends with </tool_call> and then stops." Let me check the available tools.

Looking at the functions, there's one called write_note that takes a text parameter. The description says it saves a note to disk. That's exactly what's needed here. The parameters require the text, which the user has provided. 

I need to make sure the text is exactly as specified. The user emphasized "exactly this text," so I should copy it verbatim. No other parameters are needed for write_note, just the text. 

So the function call should be write_note with the text argument set to the given string. I'll format the tool_call accordingly in JSON inside the XML tags.
</think>

<tool_call>
{"name": "write_note", "arguments": {"text": "Every call ends with </tool_call> and then stops."}}
</tool_call>
```

## Actual
Non-streaming: `[]`. Streaming when the engine delivers tokens in batches (`s1`; s<N> = N tokens per step, sall = whole output in one step): `[["write_note", ["<<unparseable>>", "{\"text\": \"Every call ends with"]]]`. Affected batchings: ['s1', 's2', 's3', 's5', 's8', 'sall', 'sr1', 'sr2', 'sr3'].

## Expected
The same tool calls regardless of how tokens are batched into deltas.

## Replay
`python realcheck.py Qwen/Qwen3-8B qwen3` in `chainprobe/` (see README there); raw data in `/bulk/agent-serving/cp/real/qwen3__Qwen3-8B.json`.
