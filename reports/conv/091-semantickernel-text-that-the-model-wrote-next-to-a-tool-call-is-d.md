# semantickernel: text that the model wrote next to a tool call is dropped from the history

- **Component**: agent framework / SDK — `semantickernel` 1.47.0
- **Invariant violated**: CLOSURE: the next prompt extends the previous prompt by exactly what the model emitted; LOG: the history a client sends is the log of what the server answered
- **Seen on**: 8 model format(s) (deepseekv31, gemma4, glm45, granite4, kimik2, minimaxm2, qwen3, qwen3coder); topologies single, switch, tool; dialects chat; streaming and non-streaming; 1369 violating checks
- **Status**: not filed by us; upstream search: **reported-open** — https://github.com/microsoft/semantic-kernel/pull/14839, https://github.com/microsoft/semantic-kernel/pull/14019

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one semantickernel single deepseekv31 deepseekv31 --only=long-loop
```

Scenario: nine rounds in one user turn: parallel calls, typed arguments, text next to a call, reasoning, a repeated call.

Scenarios in which it shows: long-loop, rich-then-more, three-turns.

## Observed (one violating check)

```json
{
 "scenario": "long-loop",
 "kind": "log:content-lost",
 "agent": "P",
 "turn": "0",
 "canary": "CANARY_pre1_XQZ"
}
```

## Expected

the next prompt extends the previous prompt by exactly what the model emitted; the history a client sends is the log of what the server answered.

## What the upstream tracker already says

> ChatMessageContent.to_dict() serializes only tool_calls for an assistant message that contains any FunctionCallContent
> so the model no longer sees what it said in the turn that called a tool

Exact match, reported as a pull request opened 2026-11-20 and still open: the OpenAI / Azure OpenAI connectors build the request from to_dict(), which drops the text of an assistant message that also has function calls. The installed semantic-kernel 1.47.0 has that code (contents/chat_message_content.py, to_dict). No separate issue was found. PR #14019 (open since 2026-05) is a different matter: the same text is not returned to the caller in non-streaming mode.
