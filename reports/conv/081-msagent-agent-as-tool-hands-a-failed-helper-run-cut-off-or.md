# msagent: agent-as-tool hands a failed helper run (cut off, or empty) to the lead as an ordinary result

- **Component**: agent framework / SDK — `msagent` 1.26.0
- **Invariant violated**: DELEGATE: a failed helper is not reported as a success; tasks and answers arrive
- **Seen on**: 11 model format(s) (deepseekv31, gemma4, glm45, granite4, hermes3, kimik2, lfm2, llama33, minimaxm2, qwen3, qwen3coder); topologies tool; dialects chat; streaming and non-streaming; 90 violating checks
- **Status**: not filed by us; upstream search: **related** — https://github.com/microsoft/agent-framework/issues/8950

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one msagent tool deepseekv31 deepseekv31 --only=helper-empty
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

> [web-search snippet, not verified] a paused WorkflowAgent child ... the tool returns an empty text result to the parent model as a success

The tracker could not be read: github.com/microsoft/agent-framework (repository page, issue search, single issue/PR pages) and the REST API all returned HTTP 404 from this host on 2026-11-25, also through the web-fetch tool. Leads come from a web-search index only. Web search returned issue #8950 'Python: Remove Agent.as_tool() in vNext', whose snippet lists weaknesses of the wrapper: it returns only final_response.text, and a paused WorkflowAgent child comes back as an empty, successful tool result. Same wrapper and a similar outcome, but the trigger is a paused workflow child, not a helper w
