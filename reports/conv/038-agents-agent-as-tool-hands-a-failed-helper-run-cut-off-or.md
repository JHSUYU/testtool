# agents: agent-as-tool hands a failed helper run (cut off, or empty) to the lead as an ordinary result

- **Component**: agent framework / SDK — `agents` 0.25.0
- **Invariant violated**: DELEGATE: a failed helper is not reported as a success; tasks and answers arrive
- **Seen on**: 11 model format(s) (deepseekv31, gemma4, glm45, granite4, hermes3, kimik2, lfm2, llama33, minimaxm2, qwen3, qwen3coder); topologies tool; dialects chat, responses; streaming and non-streaming; 200 violating checks
- **Status**: not filed by us; upstream search: **related** — https://github.com/openai/openai-agents-python/pull/2112, https://github.com/openai/openai-agents-python/pull/2714

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one agents@responses tool deepseekv31 deepseekv31 --only=helper-empty
```

Scenario: the helper's model returns an empty answer.

Scenarios in which it shows: helper-empty, helper-truncated.

## Observed (one violating check)

```json
{
 "scenario": "helper-empty",
 "kind": "delegate:helper-failure-laundered",
 "turn": "0",
 "fault": "helper-empty",
 "lead_saw": "      "
}
```

## Expected

a failed helper is not reported as a success; tasks and answers arrive.

## What the upstream tracker already says

> openai-agents-python PR #2112, body: "using `Agent.as_tool` together with `tool_use_behavior` causes the lead agent to receive blank string whenever the tool terminates early."

PR #2112 (merged 2025-11-22) made as_tool return the nested run's final_output instead of its concatenated message text; PR #2714 (merged 2026-03-19) recovers already-streamed nested output after a cancellation. Both are in the installed 0.25.0. Neither concerns a nested run whose answer was cut off or empty being reported to the parent as a normal result. Searched: 'as_tool truncated output', 'as_tool empty output', 'as_tool nested agent truncated', 'as_tool empty final output fallback', 'agent as tool error surfaced to parent', 'as_tool sub-agent truncated partial output returned to parent' 
