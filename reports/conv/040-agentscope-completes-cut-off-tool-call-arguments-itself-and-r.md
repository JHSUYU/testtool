# agentscope: completes cut-off tool-call arguments itself and runs the tool

- **Component**: agent framework / SDK — `agentscope` 2.0.7
- **Invariant violated**: ACT: tools run exactly when a model completed a call for them
- **Seen on**: 9 model format(s) (deepseekv31, glm45, hermes3, kimik2, lfm2, llama33, minimaxm2, qwen3, qwen3coder); topologies single, switch, tool; dialects chat; streaming and non-streaming; 103 violating checks
- **Status**: not filed by us; upstream search: **reported-open** — https://github.com/agentscope-ai/agentscope/issues/3194, https://github.com/agentscope-ai/agentscope/pull/3195, https://github.com/agentscope-ai/agentscope/pull/3880, https://github.com/agentscope-ai/agentscope/issues/2469

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one agentscope single deepseekv31 deepseekv31 --stream --only=fault-truncated-call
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

> AgentScope's existing JSON repair can turn that into syntactically valid JSON
> The repair restores JSON syntax, but it cannot recover the content that the model had not generated.

Exact match: #3194 (open since 2026-10-09) describes a response stopped by the output limit inside tool arguments, the repair (_json_loads_with_repair) closing the string and the tool running with the partial value. Two fix PRs are open (#3195 since 2026-10-09, #3880 since 2026-11-09); both add an opt-in guard ReActConfig(reject_truncated_tool_call=True) that is off by default. Nothing merged: the installed agentscope 2.0.7.post1 has no such option. Maintainers earlier chose repair on purpose (#2496 'apply schema-guided repair to tool arguments', merged). #2469 (open) is the neighbouring repor
