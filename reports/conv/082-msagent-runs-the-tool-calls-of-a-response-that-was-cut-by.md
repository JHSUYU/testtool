# msagent: runs the tool calls of a response that was cut by the token limit

- **Component**: agent framework / SDK — `msagent` 1.26.0
- **Invariant violated**: ACT: tools run exactly when a model completed a call for them
- **Seen on**: 3 model format(s) (gemma4, glm45, qwen3coder); topologies single, switch, tool; dialects chat; streaming and non-streaming; 62 violating checks
- **Status**: not filed by us; upstream search: **related** — https://github.com/microsoft/agent-framework/pull/8305, https://github.com/microsoft/agent-framework/pull/5211
- **Real model output**: reproduced with the output of real models cut by a real token limit, on formats gemma4 (`python -m conv.realcut`; exact prompt, exact tokens)

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one msagent single gemma4 gemma4 --only=fault-truncated-call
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

> [web-search snippet, not verified] makes finish_reason="tool_calls" the requirement before local function calls run

The tracker could not be read: github.com/microsoft/agent-framework (repository page, issue search, single issue/PR pages) and the REST API all returned HTTP 404 from this host on 2026-11-25, also through the web-fetch tool. Leads come from a web-search index only. One web search returned PR #8305 'Python: [BREAKING] Require committed finish reason for tool calls', summarised as: incomplete or cut-off call streams should no longer trigger local side effects. If that summary is right this is the same defect and it has a maintainer fix; a second search could not find the PR again, so title, stat
