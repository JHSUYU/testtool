# langgraph: cut-off tool-call markup is returned as the final answer

- **Component**: agent framework / SDK — `langgraph` LangChain 1.5.2 / LangGraph 1.2.24
- **Invariant violated**: DELEGATE: a failed helper is not reported as a success; tasks and answers arrive; END: a user turn ends with the model's final answer, after the scripted model calls
- **Seen on**: 11 model format(s) (deepseekv31, gemma4, glm45, granite4, hermes3, kimik2, lfm2, llama33, minimaxm2, qwen3, qwen3coder); topologies single, single+compact, switch, tool; dialects anthropic, chat, responses; streaming and non-streaming; 279 violating checks
- **Status**: not filed by us; upstream search: **related** — https://github.com/langchain-ai/langchain/issues/33504, https://github.com/langchain-ai/langgraph/issues/6574
- **Real model output**: reproduced with the output of real models cut by a real token limit, on formats granite4, hermes3, lfm2, qwen3 (`python -m conv.realcut`; exact prompt, exact tokens)

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one langgraph@anthropic single deepseekv31 deepseekv31 --only=fault-truncated-call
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

> langchain#33504, comment 2026-11-08: "a model reply that has only `invalid_tool_calls` still ends the `create_agent` loop, because `model_to_tools` exits when `tool_calls` is empty"
> langgraph#6574, body: "The `should_continue` node sees no tool calls and routes to END, giving the user no indication that the LLM failed to generate valid JSON."

Same symptom family (the run ends silently on a reply that was not a usable answer) but different trigger: malformed tool-call JSON / Gemini MALFORMED_FUNCTION_CALL, not a reply cut by max_tokens. #33504 is open since 2025-10 (23 comments, a collaborator suggested middleware); #6574 was closed NOT_PLANNED. No issue found that asks for finish_reason='length' to be surfaced as an error or flag by the agent (searched: 'finish_reason length', 'truncated response returned as final answer max_tokens', 'response truncated length silently returned', 'stop_reason max_tokens').
