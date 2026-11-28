# agno: cut-off tool-call markup is returned as the final answer

- **Component**: agent framework / SDK — `agno` 3.2.1
- **Invariant violated**: END: a user turn ends with the model's final answer, after the scripted model calls
- **Seen on**: 6 model format(s) (deepseekv31, granite4, hermes3, lfm2, llama33, qwen3); topologies single, switch, tool; dialects chat; streaming and non-streaming; 57 violating checks
- **Status**: not filed by us; upstream search: **reported-open** — https://github.com/agno-agi/agno/pull/8630, https://github.com/agno-agi/agno/issues/6179, https://github.com/agno-agi/agno/pull/8143
- **Real model output**: reproduced with the output of real models cut by a real token limit, on formats granite4, hermes3, lfm2, qwen3 (`python -m conv.realcut`; exact prompt, exact tokens)

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one agno single deepseekv31 deepseekv31 --only=fault-truncated-call
```

Scenario: the second model call of the first user turn is cut by the token limit in the middle of a tool call (finish_reason=length); a second user turn follows.

Scenarios in which it shows: fault-truncated-call.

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

a user turn ends with the model's final answer, after the scripted model calls.

## What the upstream tracker already says

> agno PR #8630, body: "so a truncated answer that ran out of output tokens comes back looking exactly like a clean one.. no field, no warning, no exception."
> agno#6179, body: "you just return empty response, without letting me know that this is was the issue"

Same defect: a reply stopped by the token limit is returned as a normal run output with no finish reason on the result. #6179 (open since 2026-01-26, label bug) reports it for Claude; PR #8630 (open since 2026-06-29) describes it for all providers and adds a normalized finish_reason; an earlier PR #8143 that surfaced stop_reason was closed unmerged on 2026-07-16. Nothing merged, so the installed 3.2.1 is affected. Maintainer PR #11837 (open) keeps this behaviour for replies that have some text ('returned exactly as before'). Confidence: medium-high; the reports are about truncated text in gene
