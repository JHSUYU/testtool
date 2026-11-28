# strands: agent-as-tool hands a failed helper run (cut off, or empty) to the lead as an ordinary result

- **Component**: agent framework / SDK — `strands` 1.66.0
- **Invariant violated**: DELEGATE: a failed helper is not reported as a success; tasks and answers arrive
- **Seen on**: 11 model format(s) (deepseekv31, gemma4, glm45, granite4, hermes3, kimik2, lfm2, llama33, minimaxm2, qwen3, qwen3coder); topologies tool; dialects chat; streaming and non-streaming; 82 violating checks
- **Status**: not filed by us; upstream search: **related** — https://github.com/strands-agents/harness-sdk/pull/5165, https://github.com/strands-agents/harness-sdk/issues/1264

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one strands tool deepseekv31 deepseekv31 --only=helper-empty
```

Scenario: the helper's model returns an empty answer.

Scenarios in which it shows: helper-empty.

## Observed (one violating check)

```json
{
 "scenario": "helper-empty",
 "kind": "delegate:helper-failure-laundered",
 "turn": "0",
 "fault": "helper-empty",
 "lead_saw": "      \n"
}
```

## Expected

a failed helper is not reported as a success; tasks and answers arrive.

## What the upstream tracker already says

> strands harness-sdk PR #5165, body: "The parent model had no way to tell the helper was blocked, so it misdiagnosed the failure (blamed scoping, reported "no content") instead of retrying or doing the step itself."
> strands harness-sdk PR #5165, body: "Every other stop reason (`end_turn`, `guardrail_intervened`, `limit_*`, `max_tokens`, …) → `success` with `str(result)`, exactly as before."

The tracker moved: strands-agents/sdk-python now redirects to strands-agents/harness-sdk. PR #5165 (merged 2026-10-15) fixed the same class of defect for the separate `subagent` vended tool and only for content_filtered / refusal / cancelled; end_turn with empty text and max_tokens were deliberately left as success, and Agent.as_tool is not touched. #1264 (open) is an orchestrator returning an empty result, a different symptom. Searched: 'as_tool empty', 'agent as tool empty response', 'as_tool max_tokens', 'sub-agent error returned as success', 'AgentAsTool empty result status success', 'sub-
