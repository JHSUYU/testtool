# crewai: runs the tool calls of a response that was cut by the token limit

- **Component**: agent framework / SDK — `crewai` 1.15.45
- **Invariant violated**: ACT: tools run exactly when a model completed a call for them
- **Seen on**: 3 model format(s) (gemma4, glm45, qwen3coder); topologies single, switch, tool; dialects chat; streaming and non-streaming; 62 violating checks
- **Status**: not filed by us; upstream search: **related** — https://github.com/crewAIInc/crewAI/issues/7013, https://github.com/crewAIInc/crewAI/issues/8195, https://github.com/crewAIInc/crewAI/pull/8196

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one crewai single gemma4 gemma4 --only=fault-truncated-call
```

Scenario: the second model call of the first user turn is cut by the token limit in the middle of a tool call (finish_reason=length); a second user turn follows.

Scenarios in which it shows: fault-truncated-call, helper-truncated.

## Observed (one violating check)

```json
{
 "scenario": "fault-truncated-call",
 "kind": "act:executed-uncompleted-call",
 "agent": "P",
 "tool": "get_weather",
 "args": "{\"city\": \"Tokyo\", \"unit\": \"c\"}",
 "times": "1",
 "expect": "0"
}
```

## Expected

tools run exactly when a model completed a call for them.

## What the upstream tracker already says

> crewAI#8195, body: "When an agent equipped with a search tool generates malformed tool call parameters (e.g., truncated JSON), the system executes the tool without raising warnings or triggering retries."

#7013 (finish_reason is never acted on outside Bedrock) is the same missing check but is written about truncated text answers; #8195 (closed NOT_PLANNED by the stale bot 2026-11-23; fix PR #8196 open) is about truncated arguments being repaired on the ReAct text path. A complete native tool call in a reply with finish_reason='length' is not reported. Searched: 'finish_reason length', 'max_tokens truncated tool call', 'finish_reason length tool calls executed', 'tool calls executed when response truncated max_tokens'.
