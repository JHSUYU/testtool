# langgraph: completes cut-off tool-call arguments itself and runs the tool

- **Component**: agent framework / SDK — `langgraph` LangChain 1.5.2 / LangGraph 1.2.24
- **Invariant violated**: ACT: tools run exactly when a model completed a call for them; LOG: the history a client sends is the log of what the server answered
- **Seen on**: 9 model format(s) (deepseekv31, glm45, hermes3, kimik2, lfm2, llama33, minimaxm2, qwen3, qwen3coder); topologies single, single+compact, switch, tool; dialects anthropic, chat, responses; streaming only; 621 violating checks
- **Status**: not filed by us; upstream search: **reported-open** — https://github.com/langchain-ai/langchain/issues/41285, https://github.com/langchain-ai/langchain/issues/39275, https://github.com/langchain-ai/langchain/pull/41286
- **Real model output**: reproduced with the output of real models cut by a real token limit, on formats gemma4, lfm2, qwen3 (`python -m conv.realcut`; exact prompt, exact tokens)

## Reproduction

Needs the puppet frontends of `chainprobe` (see `chainprobe/conv/README.md`; CPU only). One example:

```
python -m conv.run one langgraph@anthropic single deepseekv31 deepseekv31 --stream --only=fault-truncated-call
```

Scenario: the second model call of the first user turn is cut by the token limit in the middle of a tool call (finish_reason=length); a second user turn follows.

Scenarios in which it shows: fault-truncated-call, helper-truncated.

## Observed (one violating check)

```json
{
 "scenario": "fault-truncated-call",
 "kind": "log:arguments-changed",
 "agent": "P",
 "turn": "0",
 "got": "{'city': 'Tokyo'}",
 "expect": "('invalid', '{\"city\": \"Tokyo\", \"')"
}
```

## Expected

tools run exactly when a model completed a call for them; the history a client sends is the log of what the server answered.

## What the upstream tracker already says

> langchain#41285, body: "If a stream ends partway through a tool call's arguments, partial parsing closes the open strings and brackets and returns a well-formed dict"
> langchain#41285, comment 2026-11-21: "I reproduced the execution path with a plain streaming `create_agent` on `langchain==1.5.2` and `langchain-core==1.8.4`."

Exact match: AIMessageChunk.init_tool_calls / parse_partial_json on the final aggregated message, tool runs with healed arguments. Open since 2026-10-17 (reporter taguacil; labels bug, core), no maintainer reply, several volunteers; fix PR #41286 was closed unmerged. An earlier report, #39275 (2026-08-05), was closed NOT_PLANNED by the triage bot for its submission format, not on the merits. A third-party comment reproduces it on exactly the installed versions (langchain 1.5.2, langchain-core 1.8.4), so the installed version is affected. Comments in the thread link a public harness (agent-cuto
