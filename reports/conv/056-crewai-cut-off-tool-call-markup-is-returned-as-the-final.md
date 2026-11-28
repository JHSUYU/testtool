# crewai: cut-off tool-call markup is returned as the final answer

- **Component**: agent framework / SDK — `crewai` 1.15.45
- **Invariant violated**: END: a user turn ends with the model's final answer, after the scripted model calls
- **Seen on**: 5 model format(s) (granite4, hermes3, lfm2, llama33, qwen3); topologies single, switch, tool; dialects chat; non-streaming only; 41 violating checks
- **Status**: not filed by us; upstream search: **reported-open** — https://github.com/crewAIInc/crewAI/issues/7013, https://github.com/crewAIInc/crewAI/pull/7110, https://github.com/crewAIInc/crewAI/pull/8058
- **Real model output**: reproduced with the output of real models cut by a real token limit, on formats gemma4, granite4, hermes3, lfm2 (`python -m conv.realcut`; exact prompt, exact tokens)

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one crewai single granite4 granite4 --only=fault-truncated-call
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
 "out": "<tool_call>\n{\"name\": \"get_weather\", \"arguments\": {\"city\": \""
}
```

## Expected

a user turn ends with the model's final answer, after the scripted model calls.

## What the upstream tracker already says

> crewAI#7013, body: "a response cut off mid-sentence is handed back to the agent as if it were a complete answer."
> crewAI#7013, maintainer comment 2026-08-25: "We confirmed this is still a real gap on current `main`: only Bedrock warns when a response hits the token cap, and the other providers already have `finish_reason` in scope but never act on it."

Same defect (reply with finish_reason='length' returned as a successful result, no warning or flag; reported on 1.15.16 for OpenAI and Anthropic). A maintainer confirmed it and invited a PR; the issue was then closed NOT_PLANNED by the stale bot on 2026-11-16, the reporter asked for a reopen on 2026-11-17 and re-checked main. Fix PRs #7110 and #8058 (warning only) are open, nothing merged, so the installed 1.15.45 is affected. Classified as open/acknowledged rather than declined because the closure was the inactivity timer. Earlier, Anthropic-only reports of the same gap: #5148 (closed NOT_PLA
