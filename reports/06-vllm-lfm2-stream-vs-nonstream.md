# [DRAFT - not filed] Streaming returns different tool calls than non-streaming for the same model output (`--tool-call-parser lfm2`)

- vLLM 0.34.0, `--tool-call-parser lfm2` , served template: `LiquidAI/LFM2-1.2B`
- Real model used to obtain the output: `LFM2-1.2B` (greedy decoding, CPU), task `code-payload`
- Status: reproduced deterministically by replaying the exact model output below through the real vLLM frontend
  (engine replaced by a scripted token source). Not yet reproduced on a GPU deployment; not checked against open issues beyond a keyword search.

## Prompt
System: `You are a helpful assistant. Use tools when asked.`
User: `Use the edit tool on path a.py: replace old_string `print("a\n")` with new_string `print(f"{x!r}\\n")  # 100%`.`
Tools: get_weather, lookup, ping, edit, mcp__fs__read-file, write_note (JSON schemas in `chainprobe/fe.py`)

## Model output (verbatim)
```
<|tool_call_start|>[edit(path="a.py", old_string="print(\"a\n\")", new_string="print(f\"{x!r}\n")")]<|tool_call_end|>
```

## Actual
Non-streaming: `[]`. Streaming when the engine delivers tokens in batches (`s1`; s<N> = N tokens per step, sall = whole output in one step): `[["edit", {"path": "a.py", "old_string": "print(\"a\n\")", "new_string": "print(f\"{x!r}\n"}]]`. Affected batchings: ['s1', 's2', 's3', 's5', 's8', 'sr1', 'sr2', 'sr3'].

## Expected
The same tool calls regardless of how tokens are batched into deltas.

## Replay
`python realcheck.py LFM2-1.2B lfm2` in `chainprobe/` (see README there); raw data in `/bulk/agent-serving/cp/real/lfm2__LFM2-1.2B.json`.
