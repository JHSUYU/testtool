# langroid: tool-call arguments in history differ from what the server returned

- **Component**: agent framework / SDK — `langroid` 0.70.4
- **Invariant violated**: CLOSURE: the next prompt extends the previous prompt by exactly what the model emitted; LOG: the history a client sends is the log of what the server answered
- **Seen on**: 11 model format(s) (deepseekv31, gemma4, glm45, granite4, hermes3, kimik2, lfm2, llama33, minimaxm2, qwen3, qwen3coder); topologies single, switch, tool; dialects chat; streaming and non-streaming; 9469 violating checks
- **Status**: not filed by us; upstream search: **related** — https://github.com/langroid/langroid/issues/649

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one langroid single deepseekv31 deepseekv31 --only=long-loop
```

Scenario: nine rounds in one user turn: parallel calls, typed arguments, text next to a call, reasoning, a repeated call.

Scenarios in which it shows: delegate, delegate-parallel, empty-turn, fault-truncated-call, helper-empty, helper-truncated, long-loop, rich-then-more, three-turns, tool-error.

## Observed (one violating check)

```json
{
 "scenario": "long-loop",
 "kind": "log:arguments-changed",
 "agent": "P",
 "turn": "0",
 "got": "{'city': 'Paris', 'request': 'get_weather'}",
 "expect": "{'city': 'Paris'}"
}
```

## Expected

the next prompt extends the previous prompt by exactly what the model emitted; the history a client sends is the log of what the server answered.

## What the upstream tracker already says

> you MUST include a `request` field and set it equal to the FUNCTION/TOOL NAME you intend to use
> the function definition actually lacks the request parameter

#649 (2024-12, closed, 'fixed in #652') is about the same `request` field in native function-calling mode, but its complaint is the system-prompt instruction, not that Langroid writes "request" into the arguments of the assistant tool call it sends back to the server. No issue found for that. Searched: '"request" field tool call arguments', 'request field arguments', 'tool arguments request field message history'.
