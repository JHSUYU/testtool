# [DRAFT - not filed] Model output is mis-parsed (close-tag-in-arg) (`--tool-call-parser minicpm5`)

- vLLM 0.34.0, `--tool-call-parser minicpm5` , served template: `openbmb/MiniCPM5-1B`
- Real model used to obtain the output: `MiniCPM5-1B` (greedy decoding, CPU), task `close-tag-in-arg`
- Status: reproduced deterministically by replaying the exact model output below through the real vLLM frontend
  (engine replaced by a scripted token source). Not yet reproduced on a GPU deployment; not checked against open issues beyond a keyword search.

## Prompt
System: `You are a helpful assistant. Use tools when asked.`
User: `Save a note with exactly this text: Every call ends with </function> and then stops.`
Tools: get_weather, lookup, ping, edit, mcp__fs__read-file, write_note (JSON schemas in `chainprobe/fe.py`)

## Model output (verbatim)
```
<think>
The user wants me to save a note with exactly the text: "Every call ends with </function> and then stops." I need to use the write_note function to save this note.

Let me check the function parameters:
- write_note: requires a "text" parameter which is a string.

The text to save is: "Every call ends with </function> and then stops."

I'll call write_note with this text.
</think>

<function name="write_note"><param name="text">Every call ends with </function> and then stops.</param></function>
```

## Actual
The model's output contains the requested payload verbatim, but the non-streaming response is calls=`[]` content=`'<think>\nThe user wants me to save a note with exactly the text: "Every call ends with </function> and then stops." I need to use the write_note function to save'`.

## Expected
The tool call with the argument exactly as the model wrote it.

## Replay
`python realcheck.py MiniCPM5-1B minicpm5` in `chainprobe/` (see README there); raw data in `/bulk/agent-serving/cp/real/minicpm5__MiniCPM5-1B.json`.
