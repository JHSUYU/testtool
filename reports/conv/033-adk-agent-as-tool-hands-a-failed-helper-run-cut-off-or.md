# adk: agent-as-tool hands a failed helper run (cut off, or empty) to the lead as an ordinary result

- **Component**: agent framework / SDK — `adk` 2.14.1
- **Invariant violated**: DELEGATE: a failed helper is not reported as a success; tasks and answers arrive
- **Seen on**: 11 model format(s) (deepseekv31, gemma4, glm45, granite4, hermes3, kimik2, lfm2, llama33, minimaxm2, qwen3, qwen3coder); topologies tool; dialects chat; streaming and non-streaming; 76 violating checks
- **Status**: not filed by us; upstream search: **related** — https://github.com/google/adk-python/issues/7246, https://github.com/google/adk-python/issues/7245, https://github.com/google/adk-python/pull/7249

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one adk tool deepseekv31 deepseekv31 --only=helper-truncated
```

Scenario: the helper's model output is cut by the token limit in the middle of a tool call.

Scenarios in which it shows: helper-empty, helper-truncated.

## Observed (one violating check)

```json
{
 "scenario": "helper-truncated",
 "kind": "delegate:helper-failure-laundered",
 "turn": "0",
 "fault": "helper-truncation",
 "lead_saw": "{\"result\": \"Maximum tokens reached\"}"
}
```

## Expected

a failed helper is not reported as a success; tasks and answers arrive.

## What the upstream tracker already says

> adk-python#7246, body: "If the wrapped agent's run ends on an event that carries only function call/response parts, the result is `""` even though the agent produced an output."
> adk-python#7245, body: "In both cases `AgentTool.run_async` returns `""` and the caller's model gets `{"result": ""}` as the tool response."

Same area (AgentTool reduces the nested run to the text of its last event and returns "" as a normal result), other triggers: #7246 (open, label wip; fix PR #7249 open) is a final event with only function parts, #7245 (closed completed) is a human-in-the-loop pause. A helper whose answer was cut by the token limit, or was empty, being returned as an ordinary result is not reported. Searched: 'AgentTool empty response', 'AgentTool truncated', 'AgentTool MAX_TOKENS', 'AgentTool error returned', 'AgentTool finish_reason', 'AgentTool error_code error_message sub-agent', 'agent tool swallows error 
