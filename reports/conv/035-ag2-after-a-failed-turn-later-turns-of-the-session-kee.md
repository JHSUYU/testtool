# ag2: after a failed turn, later turns of the session keep failing in the client

- **Component**: agent framework / SDK — `ag2` 1.3.4
- **Invariant violated**: END: a user turn ends with the model's final answer, after the scripted model calls
- **Seen on**: 7 model format(s) (deepseekv31, hermes3, kimik2, lfm2, llama33, minimaxm2, qwen3); topologies single, switch, tool; dialects chat; streaming and non-streaming; 66 violating checks
- **Status**: not filed by us; upstream search: **reported-open** — https://github.com/ag2ai/ag2/pull/3404
- **Real model output**: reproduced with the output of real models cut by a real token limit, on formats hermes3, lfm2 (`python -m conv.realcut`; exact prompt, exact tokens)

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one ag2 single deepseekv31 deepseekv31 --stream --only=fault-truncated-call
```

Scenario: the second model call of the first user turn is cut by the token limit in the middle of a tool call (finish_reason=length); a second user turn follows.

Scenarios in which it shows: fault-truncated-call.

## Observed (one violating check)

```json
{
 "scenario": "fault-truncated-call",
 "kind": "end:turn-raised",
 "turn": "1",
 "after_fault": "True",
 "err": "JSONDecodeError: Unterminated string starting at: line 1 column 19 (char 18)"
}
```

## Expected

a user turn ends with the model's final answer, after the scripted model calls.

## What the upstream tracker already says

> The next request then crashes while the history is being converted for the provider, because the mappers parse the stored string again
> The JSONDecodeError escapes convert_messages, so the conversation can't continue and the model never sees the tool error it should recover from.

Same trigger (a tool call cut off by max_tokens leaves truncated JSON in ToolCallEvent.arguments) and same wrong behaviour (every later request raises JSONDecodeError while the history is converted; json.loads / json.dumps(serialized_arguments) for Anthropic, Gemini, Bedrock, Ollama, OpenAI, DashScope). Reported only as a pull request, open since 2026-10-11 ('Related issue number: N/A (no existing issue found)'); a reviewer reproduced it independently. Not merged: the installed ag2 1.3.4 has neither safe_serialized_arguments nor safe_arguments_string.
