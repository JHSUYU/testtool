# agno: runs the tool calls of a response that was cut by the token limit

- **Component**: agent framework / SDK — `agno` 3.2.1
- **Invariant violated**: ACT: tools run exactly when a model completed a call for them
- **Seen on**: 3 model format(s) (gemma4, glm45, qwen3coder); topologies single, switch, tool; dialects chat; streaming and non-streaming; 62 violating checks
- **Status**: not filed by us; upstream search: **related** — https://github.com/agno-agi/agno/pull/6911, https://github.com/agno-agi/agno/pull/11837, https://github.com/agno-agi/agno/issues/6910
- **Real model output**: reproduced with the output of real models cut by a real token limit, on formats gemma4 (`python -m conv.realcut`; exact prompt, exact tokens)

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one agno single gemma4 gemma4 --only=fault-truncated-call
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

> agno PR #6911, body: "Tool-call-only responses with `finish_reason=length` are also allowed through (the model produced valid tool calls even if output was cut short)."
> agno PR #11837, body: "A response cut off after some text, or after a tool call, is returned exactly as before."

Truncation handling was reported for the EMPTY reply only (#6910, closed completed 2026-04-07; follow-up PRs #6911 and #11837 are open, the latter by a maintainer, 2026-11-23). Both PRs explicitly keep tool calls of a length-terminated reply executable, so the finding is a stated design choice rather than a known bug. No issue asks for such calls to be rejected. Searched: 'finish_reason length', 'max_tokens truncated tool call', 'truncated tool call arguments', 'tool call executed when finish_reason length'.
