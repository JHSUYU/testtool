# smolagents: completes cut-off tool-call arguments itself and runs the tool

- **Component**: agent framework / SDK — `smolagents` 1.26.0
- **Invariant violated**: ACT: tools run exactly when a model completed a call for them
- **Seen on**: 5 model format(s) (hermes3, kimik2, llama33, minimaxm2, qwen3coder); topologies single, switch, tool; dialects chat; streaming and non-streaming; 41 violating checks
- **Status**: not filed by us; upstream search: **reported-open** — https://github.com/huggingface/smolagents/issues/2951, https://github.com/huggingface/smolagents/pull/2982
- **Real model output**: reproduced with the output of real models cut by a real token limit, on formats qwen3 (`python -m conv.realcut`; exact prompt, exact tokens)

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one smolagents single hermes3 hermes3 --stream --only=fault-truncated-call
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
 "args": "{\"city\": \"{\\\"city\\\": \\\"\", \"unit\": \"c\"}",
 "times": "1",
 "expect": "0"
}
```

## Expected

tools run exactly when a model completed a call for them.

## What the upstream tracker already says

> smolagents#2951, body: "smolagents 1.26.0 still calls the tool when a model returns a native tool call whose `function.arguments` is not valid JSON, such as the truncated object `{"status": "archived"`."
> smolagents#2951, body: "For a tool with one input, the whole raw string becomes that input's value."

Exact match (parse_json_if_needed returns the unparsed fragment, the tool is called with it). Open since 2026-10-10 with label bug, reported against 1.26.0 (the installed version) and reproduced on main 1.27.0.dev0. Fix PRs #2982 and #3004 were both closed unmerged on 2026-11-15 (label needs-assigned-issue: PRs need an issue assigned to their author), so no fix is released.
