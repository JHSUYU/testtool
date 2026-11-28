# griptape: cut-off tool-call markup is returned as the final answer

- **Component**: agent framework / SDK — `griptape` 1.13.0
- **Invariant violated**: END: a user turn ends with the model's final answer, after the scripted model calls
- **Seen on**: 6 model format(s) (deepseekv31, granite4, hermes3, lfm2, llama33, qwen3); topologies single, switch, tool; dialects chat; non-streaming only; 50 violating checks
- **Status**: not filed by us; upstream search: **related** — https://github.com/griptape-ai/griptape/issues/2333, https://github.com/griptape-ai/griptape/pull/2336, https://github.com/griptape-ai/griptape/issues/1982
- **Real model output**: reproduced with the output of real models cut by a real token limit, on formats gemma4, granite4, hermes3, lfm2, qwen3 (`python -m conv.realcut`; exact prompt, exact tokens)

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one griptape single deepseekv31 deepseekv31 --only=fault-truncated-call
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

> Nothing in the return value or the logs at default level indicates that the output was cut off.
> A truncated answer is indistinguishable from a complete one.

Same wrong behaviour, but reported for AnthropicPromptDriver (stop_reason 'max_tokens' dropped); #2333 is open since 2026-09-10 with PR #2336 open, and the older #1982 (open) asks for logging when max_tokens is hit. A commenter adds that AmazonBedrockPromptDriver does the same. Nobody mentions OpenAiChatPromptDriver / finish_reason 'length', which is the driver measured here. Searched: 'finish_reason', 'max_tokens truncated', 'truncated', 'incomplete response token limit', 'OpenAiChatPromptDriver finish_reason'.
