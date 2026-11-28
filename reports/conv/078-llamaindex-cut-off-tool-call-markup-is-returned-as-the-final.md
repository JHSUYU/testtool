# llamaindex: cut-off tool-call markup is returned as the final answer

- **Component**: agent framework / SDK — `llamaindex` 0.14.26
- **Invariant violated**: DELEGATE: a failed helper is not reported as a success; tasks and answers arrive; END: a user turn ends with the model's final answer, after the scripted model calls
- **Seen on**: 11 model format(s) (deepseekv31, gemma4, glm45, granite4, hermes3, kimik2, lfm2, llama33, minimaxm2, qwen3, qwen3coder); topologies handoff, single, single+compact, switch, tool; dialects chat, responses; streaming and non-streaming; 321 violating checks
- **Status**: not filed by us; upstream search: **related** — https://github.com/run-llama/llama_index/issues/24348
- **Real model output**: reproduced with the output of real models cut by a real token limit, on formats granite4, hermes3, lfm2, qwen3 (`python -m conv.realcut`; exact prompt, exact tokens)

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one llamaindex@responses single deepseekv31 deepseekv31 --only=fault-truncated-call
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

> llama_index#24348, body: "`FunctionAgent` returns the partial text as the final answer. There is no exception and no retry, so the caller cannot tell a cut-off answer from a complete one."

Same wrong behaviour, different trigger: #24348 (open since 2026-11-20, llama-index-core 0.14.26, no maintainer reply yet) is a stream that ends with NO finish_reason; the finding is a reply the server marks finish_reason='length'. Searched: 'max_tokens truncated response agent final', 'finish_reason length agent' -> nothing for the explicit-length case.
