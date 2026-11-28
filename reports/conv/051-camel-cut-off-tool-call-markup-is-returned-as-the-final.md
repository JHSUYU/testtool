# camel: cut-off tool-call markup is returned as the final answer

- **Component**: agent framework / SDK — `camel` 0.2.90
- **Invariant violated**: DELEGATE: a failed helper is not reported as a success; tasks and answers arrive; END: a user turn ends with the model's final answer, after the scripted model calls
- **Seen on**: 4 model format(s) (deepseekv31, granite4, kimik2, qwen3); topologies single, switch, tool; dialects chat; streaming only; 22 violating checks
- **Status**: not filed by us; upstream search: **related** — https://github.com/camel-ai/camel/issues/4399, https://github.com/camel-ai/camel/pull/4400
- **Real model output**: reproduced with the output of real models cut by a real token limit, on formats hermes3 (`python -m conv.realcut`; exact prompt, exact tokens)

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one camel single deepseekv31 deepseekv31 --stream --only=fault-truncated-call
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
 "out": "    "
}
```

## Expected

a failed helper is not reported as a success; tasks and answers arrive; a user turn ends with the model's final answer, after the scripted model calls.

## What the upstream tracker already says

> the streaming chunk-processing paths never read self.response_terminators and hard-code terminated=False in the final ChatAgentResponse

#4399 (open, PR #4400 open) is about the same code path, the streaming branch of ChatAgent not reporting how a step ended, but its trigger is response_terminators being ignored, not a model answer cut by max_tokens being returned as the final answer with finish reason 'stop'. Nothing found for that (searched: 'streaming finish_reason', 'finish_reasons streaming', 'streaming truncated', 'streaming finish_reason termination_reasons').
