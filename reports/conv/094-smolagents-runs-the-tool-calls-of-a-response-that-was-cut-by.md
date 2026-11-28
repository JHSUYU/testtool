# smolagents: runs the tool calls of a response that was cut by the token limit

- **Component**: agent framework / SDK — `smolagents` 1.26.0
- **Invariant violated**: ACT: tools run exactly when a model completed a call for them
- **Seen on**: 3 model format(s) (gemma4, glm45, qwen3coder); topologies single, switch, tool; dialects chat; streaming and non-streaming; 38 violating checks
- **Status**: not filed by us; upstream search: **related** — https://github.com/huggingface/smolagents/issues/3131, https://github.com/huggingface/smolagents/pull/3132, https://github.com/huggingface/smolagents/issues/3224
- **Real model output**: reproduced with the output of real models cut by a real token limit, on formats qwen3 (`python -m conv.realcut`; exact prompt, exact tokens)

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one smolagents single gemma4 gemma4 --only=fault-truncated-call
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

> smolagents#3131, body: "`CodeAgent` executes the code block it finds in the model's reply. When the reply is cut off in the middle of that code block, the closing tag is missing."
> smolagents PR #3132, maintainer comment 2026-11-15: "Closing it is not a judgement on the code."

Same idea for the other agent class: #3131 is CodeAgent running a code action from a reply with finish_reason='length'; the finding is ToolCallingAgent running a complete native tool call. #3131 was closed by its reporter after the fix PR #3132 was closed for process reasons (unassigned issue); nothing merged. #3224 (open) is a stream ending early inside final_answer. Searched: 'finish_reason length', 'max_tokens truncated tool call', 'tool call executed when output truncated max_tokens ToolCallingAgent'.
