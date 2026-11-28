# agentscope: cut-off tool-call markup is returned as the final answer

- **Component**: agent framework / SDK — `agentscope` 2.0.7
- **Invariant violated**: DELEGATE: a failed helper is not reported as a success; tasks and answers arrive; END: a user turn ends with the model's final answer, after the scripted model calls
- **Seen on**: 11 model format(s) (deepseekv31, gemma4, glm45, granite4, hermes3, kimik2, lfm2, llama33, minimaxm2, qwen3, qwen3coder); topologies single, switch, tool; dialects chat; streaming and non-streaming; 83 violating checks
- **Status**: not filed by us; upstream search: **reported-open** — https://github.com/agentscope-ai/agentscope/pull/2323, https://github.com/agentscope-ai/agentscope/issues/2321

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one agentscope single deepseekv31 deepseekv31 --only=fault-truncated-call
```

Scenario: the second model call of the first user turn is cut by the token limit in the middle of a tool call (finish_reason=length); a second user turn follows.

Scenarios in which it shows: fault-truncated-call, helper-truncated.

## Observed (one violating check)

```json
{
 "scenario": "fault-truncated-call",
 "kind": "fault:returned-as-answer",
 "turn": "0",
 "fault": "truncation",
 "out": ""
}
```

## Expected

a failed helper is not reported as a success; tasks and answers arrive; a user turn ends with the model's final answer, after the scripted model calls.

## What the upstream tracker already says

> When an upstream model stops because it reaches its output token limit, AgentScope currently loses the provider's termination reason and reports the response as completed.
> This makes truncated responses indistinguishable from normally completed responses.

PR #2323 (open since 2026-08-14, 'Fixes #2321') states the defect in the same terms: a reply cut by the token limit ends as a completed reply with no signal. The linked user issue #2321 (open, marked stale 2026-10-15) is short and vague (the agent's answer stops abruptly with no hint once the output is long), so the match rests on the PR text. Not merged; the installed 2.0.7.post1 has no length / max_tokens finished reason.
