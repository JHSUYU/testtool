# Upstream matches, share A

Read-only check, 2026-11-25: for each finding, has the same defect already been reported in the project's public tracker?
Method: unauthenticated GitHub issue search (REST `search/issues`, issues and pull requests, technical terms only), then reading the
candidate issue pages and, for a few pull requests, their comments. Nothing was posted anywhere.

Installed versions the findings were made on: langchain 1.5.2, langchain-core 1.8.4, langchain-openai 1.8.5, langgraph 1.2.24, langgraph-prebuilt 1.1.3, langchain-classic 1.1.0, openai-agents 0.25.0 (venv) / 0.26.0 (venv4), pydantic-ai-slim 2.71.0, autogen 0.7.5, llama-index-core 0.14.26, llama-index-llms-openai 0.9.0, crewai 1.15.45, smolagents 1.26.0, strands-agents 1.66.0, google-adk 2.14.1, agno 3.2.1.

Status meanings: **reported-fixed** = same defect, fixed upstream; **reported-open** = same defect, open or acknowledged;
**reported-declined** = same defect, closed as intended / not accepted; **related** = same area, not the same trigger and behaviour;
**not-found** = nothing after the searches listed in the note. "Same defect" was applied strictly.

## Counts

| status | n | finding ids |
|---|---|---|
| reported-fixed | 0 | - |
| reported-open | 6 | 19, 31, 38, 49, 60, 62 |
| reported-declined | 2 | 12, 37 |
| related | 17 | 6, 7, 11, 13, 17, 18, 29, 30, 39, 40, 47, 48, 50, 54, 61, 63, 64 |
| not-found | 6 | 20, 21, 22, 27, 28, 46 |

## Overview

| id | owner | mechanism | status | main reference |
|---|---|---|---|---|
| 6 | adk | agent-as-tool hands a failed helper run (cut off, or empty) to the lead as an ordinary result | related | https://github.com/google/adk-python/issues/7246 |
| 7 | adk | runs the tool calls of a response that was cut by the token limit | related | https://github.com/google/adk-python/issues/4482 |
| 11 | agents | agent-as-tool hands a failed helper run (cut off, or empty) to the lead as an ordinary result | related | https://github.com/openai/openai-agents-python/pull/2112 |
| 12 | agents | runs the tool calls of a response that was cut by the token limit | reported-declined | https://github.com/openai/openai-agents-python/pull/4247 |
| 13 | agents | cut-off tool-call markup is returned as the final answer | related | https://github.com/openai/openai-agents-python/issues/4510 |
| 17 | agno | agent-as-tool hands a failed helper run (cut off, or empty) to the lead as an ordinary result | related | https://github.com/agno-agi/agno/pull/6386 |
| 18 | agno | runs the tool calls of a response that was cut by the token limit | related | https://github.com/agno-agi/agno/pull/6911 |
| 19 | agno | cut-off tool-call markup is returned as the final answer | reported-open | https://github.com/agno-agi/agno/pull/8630 |
| 20 | autogen | agent-as-tool hands a failed helper run (cut off, or empty) to the lead as an ordinary result | not-found | - |
| 21 | autogen | runs the tool calls of a response that was cut by the token limit | not-found | - |
| 22 | autogen | cut-off tool-call markup is returned as the final answer | not-found | - |
| 27 | crewai | text that the model wrote next to a tool call is dropped from the history | not-found | - |
| 28 | crewai | agent-as-tool hands a failed helper run (cut off, or empty) to the lead as an ordinary result | not-found | - |
| 29 | crewai | delegation loses the task | related | https://github.com/crewAIInc/crewAI/issues/7332 |
| 30 | crewai | runs the tool calls of a response that was cut by the token limit | related | https://github.com/crewAIInc/crewAI/issues/7013 |
| 31 | crewai | cut-off tool-call markup is returned as the final answer | reported-open | https://github.com/crewAIInc/crewAI/issues/7013 |
| 37 | langgraph | tool calls without results stay in the stored history after a failure | reported-declined | https://github.com/langchain-ai/langgraph/issues/6486 |
| 38 | langgraph | completes cut-off tool-call arguments itself and runs the tool | reported-open | https://github.com/langchain-ai/langchain/issues/41285 |
| 39 | langgraph | cut-off tool-call markup is returned as the final answer | related | https://github.com/langchain-ai/langchain/issues/33504 |
| 40 | langgraph | runs the tool calls of a response that was cut by the token limit | related | https://github.com/langchain-ai/langchain/issues/41285 |
| 46 | lcclassic | cut-off tool-call markup is returned as the final answer | not-found | - |
| 47 | lcclassic | runs the tool calls of a response that was cut by the token limit | related | https://github.com/langchain-ai/langchain/issues/41285 |
| 48 | llamaindex | cut-off tool-call markup is returned as the final answer | related | https://github.com/run-llama/llama_index/issues/24348 |
| 49 | llamaindex | completes cut-off tool-call arguments itself and runs the tool | reported-open | https://github.com/run-llama/llama_index/issues/24102 |
| 50 | llamaindex | runs the tool calls of a response that was cut by the token limit | related | https://github.com/run-llama/llama_index/issues/24102 |
| 54 | pydanticai | runs the tool calls of a response that was cut by the token limit | related | https://github.com/pydantic/pydantic-ai/issues/12399 |
| 60 | smolagents | completes cut-off tool-call arguments itself and runs the tool | reported-open | https://github.com/huggingface/smolagents/issues/2951 |
| 61 | smolagents | runs the tool calls of a response that was cut by the token limit | related | https://github.com/huggingface/smolagents/issues/3131 |
| 62 | smolagents | delegation loses the task | reported-open | https://github.com/huggingface/smolagents/issues/1781 |
| 63 | strands | agent-as-tool hands a failed helper run (cut off, or empty) to the lead as an ordinary result | related | https://github.com/strands-agents/harness-sdk/pull/5165 |
| 64 | strands | delegation loses the task | related | https://github.com/strands-agents/harness-sdk/pull/1932 |

## Things to know before reporting

- All three "completes cut-off arguments" findings (38, 49, 60) were filed upstream by third parties in 2026-10 and 2026-11. Some of
  these reports come with public test harnesses that script a fake OpenAI-compatible server (linked from langchain#41285,
  llama_index#24102, smolagents#3131). They are independent prior reports of the same behaviour.
- No finding in this share is fixed upstream. Where a fix exists it covers a neighbouring case only (empty truncated reply, unparsable
  arguments), and those partial fixes are already in the installed versions.
- "Runs the tool calls of a response cut by the token limit" (a complete call with finish_reason=length) is unreported in every tracker
  except the OpenAI Agents SDK, where a fix PR was closed pending evidence from a real provider. In Agno the open truncation PRs say
  such calls are let through on purpose, and Pydantic AI's stated rule is that only arguments that do not parse count as cut off.
- The Strands tracker is now strands-agents/harness-sdk (sdk-python redirects there).

## Details

### reported-open

#### 19. agno: cut-off tool-call markup is returned as the final answer

- https://github.com/agno-agi/agno/pull/8630
- https://github.com/agno-agi/agno/issues/6179
- https://github.com/agno-agi/agno/pull/8143

> agno PR #8630, body: "so a truncated answer that ran out of output tokens comes back looking exactly like a clean one.. no field, no warning, no exception."

> agno#6179, body: "you just return empty response, without letting me know that this is was the issue"

Same defect: a reply stopped by the token limit is returned as a normal run output with no finish reason on the result. #6179 (open since 2026-01-26, label bug) reports it for Claude; PR #8630 (open since 2026-06-29) describes it for all providers and adds a normalized finish_reason; an earlier PR #8143 that surfaced stop_reason was closed unmerged on 2026-07-16. Nothing merged, so the installed 3.2.1 is affected. Maintainer PR #11837 (open) keeps this behaviour for replies that have some text ('returned exactly as before'). Confidence: medium-high; the reports are about truncated text in general, not specifically about tool-call markup that the server returned as text.

#### 31. crewai: cut-off tool-call markup is returned as the final answer

- https://github.com/crewAIInc/crewAI/issues/7013
- https://github.com/crewAIInc/crewAI/pull/7110
- https://github.com/crewAIInc/crewAI/pull/8058

> crewAI#7013, body: "a response cut off mid-sentence is handed back to the agent as if it were a complete answer."

> crewAI#7013, maintainer comment 2026-08-25: "We confirmed this is still a real gap on current `main`: only Bedrock warns when a response hits the token cap, and the other providers already have `finish_reason` in scope but never act on it."

Same defect (reply with finish_reason='length' returned as a successful result, no warning or flag; reported on 1.15.16 for OpenAI and Anthropic). A maintainer confirmed it and invited a PR; the issue was then closed NOT_PLANNED by the stale bot on 2026-11-16, the reporter asked for a reopen on 2026-11-17 and re-checked main. Fix PRs #7110 and #8058 (warning only) are open, nothing merged, so the installed 1.15.45 is affected. Classified as open/acknowledged rather than declined because the closure was the inactivity timer. Earlier, Anthropic-only reports of the same gap: #5148 (closed NOT_PLANNED).

#### 38. langgraph: completes cut-off tool-call arguments itself and runs the tool

- https://github.com/langchain-ai/langchain/issues/41285
- https://github.com/langchain-ai/langchain/issues/39275
- https://github.com/langchain-ai/langchain/pull/41286

> langchain#41285, body: "If a stream ends partway through a tool call's arguments, partial parsing closes the open strings and brackets and returns a well-formed dict"

> langchain#41285, comment 2026-11-21: "I reproduced the execution path with a plain streaming `create_agent` on `langchain==1.5.2` and `langchain-core==1.8.4`."

Exact match: AIMessageChunk.init_tool_calls / parse_partial_json on the final aggregated message, tool runs with healed arguments. Open since 2026-10-17 (reporter taguacil; labels bug, core), no maintainer reply, several volunteers; fix PR #41286 was closed unmerged. An earlier report, #39275 (2026-08-05), was closed NOT_PLANNED by the triage bot for its submission format, not on the merits. A third-party comment reproduces it on exactly the installed versions (langchain 1.5.2, langchain-core 1.8.4), so the installed version is affected. Comments in the thread link a public harness (agent-cutoff-bench) that tests the same cut-off cases against several frameworks.

#### 49. llamaindex: completes cut-off tool-call arguments itself and runs the tool

- https://github.com/run-llama/llama_index/issues/24102
- https://github.com/run-llama/llama_index/pull/24281
- https://github.com/run-llama/llama_index/pull/24103

> llama_index#24102, body: "The repaired dict lands in `tool_calls`, `invalid_tool_calls` stays empty, and `FunctionAgent` executes it."

> llama_index#24102, body: "Nothing in that path looks at whether the reply actually finished."

Exact match (get_tool_calls_from_response + parse_partial_json, FunctionAgent runs the repaired call). Open since 2026-11-09 (reporter simin-yuan; llama-index-core 0.14.25 and main), no maintainer reply. The reporter's fix PR #24103 was closed unmerged; PR #24281 (open, another contributor) would bump llama-index-llms-openai 0.9.0 -> 0.9.1, so the installed 0.14.26 / 0.9.0 is affected. The issue links a public harness (agent-faultbench) built for this class of test.

#### 60. smolagents: completes cut-off tool-call arguments itself and runs the tool

- https://github.com/huggingface/smolagents/issues/2951
- https://github.com/huggingface/smolagents/pull/2982

> smolagents#2951, body: "smolagents 1.26.0 still calls the tool when a model returns a native tool call whose `function.arguments` is not valid JSON, such as the truncated object `{"status": "archived"`."

> smolagents#2951, body: "For a tool with one input, the whole raw string becomes that input's value."

Exact match (parse_json_if_needed returns the unparsed fragment, the tool is called with it). Open since 2026-10-10 with label bug, reported against 1.26.0 (the installed version) and reproduced on main 1.27.0.dev0. Fix PRs #2982 and #3004 were both closed unmerged on 2026-11-15 (label needs-assigned-issue: PRs need an issue assigned to their author), so no fix is released.

#### 62. smolagents: delegation loses the task

- https://github.com/huggingface/smolagents/issues/1781
- https://github.com/huggingface/smolagents/pull/1957

> smolagents#1781, body: "When calling the same managed agent multiple times **in one step in parallel**, all calls produce identical or very similar results instead of executing independently."

> smolagents#1781, body: "all __call___ methods would be on the same agent instance, therefore sharing and overwriting the agent state."

Same trigger (several calls to one managed agent in one step, run in the tool thread pool on one object) and same effect (one task's state overwrites the other). Open since 2025-09-22 with label bug; fix PR #1957 was closed unmerged by a maintainer on 2026-11-15 (backlog / needs-assigned-issue policy). The installed 1.26.0 is affected.

### reported-declined

#### 12. agents: runs the tool calls of a response that was cut by the token limit

- https://github.com/openai/openai-agents-python/pull/4247
- https://github.com/openai/openai-agents-python/issues/3861

> openai-agents-python PR #4247, maintainer comment 2026-08-06: "Failing closed when a provider explicitly reports a truncated function call is a reasonable direction, but this PR is currently backed only by manually constructed responses."

> openai-agents-python PR #4247, maintainer comment 2026-08-06: "We can reconsider it with a reproducible named-provider/model case or redacted raw response/stream where a function call ends with `finish_reason="length"` and reaches the runner, ideally with syntactically valid truncated arguments."

Same defect, raised as a fix PR ('reject truncated function calls ... even when the accumulated fragment happens to be valid JSON'). A maintainer closed it unmerged within minutes: reasonable direction, but it would change released default behaviour and needs evidence from a real provider/model. No fix exists, so the installed 0.25.0 is affected. The finding's vLLM runs (a named model returning a complete call with finish_reason='length') are the kind of evidence the maintainer asked for. The PR linked #3861 (closed, label wontfix), which the maintainer says is a different condition (missing id/name).

#### 37. langgraph: tool calls without results stay in the stored history after a failure

- https://github.com/langchain-ai/langgraph/issues/6486
- https://github.com/langchain-ai/langgraph/issues/7412
- https://github.com/langchain-ai/langgraph/issues/6726
- https://github.com/langchain-ai/langchain/issues/33348

> langgraph#6486, contributor comment 2026-10-19: "this default changed on purpose in langgraph-prebuilt 1.0.2 and is documented on handle_tool_errors: ToolNode now only turns invalid-argument errors into a ToolMessage and re-raises errors from inside the tool"

> langgraph#6726, body: "This leaves the message history in an invalid state where an `AIMessage` has `tool_calls` without corresponding `ToolMessages`."

Same trigger (a tool raises under the default handler; #7412 is the parallel-call variant: 'discards results from sibling tool calls'). #6486 was closed NOT_PLANNED as an intended default, #7412 closed as its duplicate; a user comment in #6486 shows the follow-up request failing with tool_use ids without tool_result. The stored-history consequence itself is stated only in that comment and in #6726 (open, but for asyncio.CancelledError with handle_tool_errors=True). langchain#33348 (closed completed) asked for configurable handling in create_agent; the answer was opt-in wrap_tool_call / ToolErrorMiddleware (PR langchain#38781, merged 2026-07-14, present in the installed 1.5.2 but not enabled by default). Confidence: medium, because the declined report is about the re-raise, not about repairing the checkpoint.

### related

#### 6. adk: agent-as-tool hands a failed helper run (cut off, or empty) to the lead as an ordinary result

- https://github.com/google/adk-python/issues/7246
- https://github.com/google/adk-python/issues/7245
- https://github.com/google/adk-python/pull/7249

> adk-python#7246, body: "If the wrapped agent's run ends on an event that carries only function call/response parts, the result is `""` even though the agent produced an output."

> adk-python#7245, body: "In both cases `AgentTool.run_async` returns `""` and the caller's model gets `{"result": ""}` as the tool response."

Same area (AgentTool reduces the nested run to the text of its last event and returns "" as a normal result), other triggers: #7246 (open, label wip; fix PR #7249 open) is a final event with only function parts, #7245 (closed completed) is a human-in-the-loop pause. A helper whose answer was cut by the token limit, or was empty, being returned as an ordinary result is not reported. Searched: 'AgentTool empty response', 'AgentTool truncated', 'AgentTool MAX_TOKENS', 'AgentTool error returned', 'AgentTool finish_reason', 'AgentTool error_code error_message sub-agent', 'agent tool swallows error returns empty'.

#### 7. adk: runs the tool calls of a response that was cut by the token limit

- https://github.com/google/adk-python/issues/4482
- https://github.com/google/adk-python/issues/6716
- https://github.com/google/adk-python/pull/7558
- https://github.com/google/adk-python/pull/8192

> adk-python#4482, body: "When `finish_reason == "length"` (which LiteLLM returns when `MAX_TOKENS` is hit), the accumulated `function_calls` dict is never yielded and is silently discarded."

> adk-python#6716, collaborator comment 2026-08-14: "The guard in _finalize_tool_call_response only checks JSON validity when finish_reason=='length' so a stream that just dies mid-tool-call slips right past it."

The LiteLlm history explains the finding: #4482 (closed completed 2026-03-10) made the adapter emit tool calls of a length-terminated reply instead of dropping them, and the guard added with it (see #6716, closed completed 2026-09-08) rejects them only when the arguments do not parse. All later reports and fixes (#6716, PR #7558 for Claude, PR #8192 for OpenAILlm, open) are about unparsable arguments. A complete call with finish_reason='length' still runs in the installed 2.14.1 and is not reported. Searched: 'finish_reason length tool call LiteLlm', 'MAX_TOKENS function call executed', 'tool call executed despite MAX_TOKENS complete arguments', 'LiteLlm length finish_reason function call still runs'.

#### 11. agents: agent-as-tool hands a failed helper run (cut off, or empty) to the lead as an ordinary result

- https://github.com/openai/openai-agents-python/pull/2112
- https://github.com/openai/openai-agents-python/pull/2714

> openai-agents-python PR #2112, body: "using `Agent.as_tool` together with `tool_use_behavior` causes the lead agent to receive blank string whenever the tool terminates early."

PR #2112 (merged 2025-11-22) made as_tool return the nested run's final_output instead of its concatenated message text; PR #2714 (merged 2026-03-19) recovers already-streamed nested output after a cancellation. Both are in the installed 0.25.0. Neither concerns a nested run whose answer was cut off or empty being reported to the parent as a normal result. Searched: 'as_tool truncated output', 'as_tool empty output', 'as_tool nested agent truncated', 'as_tool empty final output fallback', 'agent as tool error surfaced to parent', 'as_tool sub-agent truncated partial output returned to parent' -> nothing closer.

#### 13. agents: cut-off tool-call markup is returned as the final answer

- https://github.com/openai/openai-agents-python/issues/4510
- https://github.com/openai/openai-agents-python/pull/4513
- https://github.com/openai/openai-agents-python/issues/4885

> openai-agents-python#4510, body: "`finish_reason` is read once for a `logger.debug` line and then discarded, so nothing downstream can recover it."

> openai-agents-python PR #4513, body: "A `finish_reason="length"` completion with no assistant text, tool call, or refusal raises a `ModelBehaviorError` instead of collapsing into an empty turn"

Reported and fixed only for the EMPTY truncated completion (#4510 closed completed by PR #4513, merged 2026-08-20; #4885 is the LiteLLM/AnyLLM twin). That fix is in the installed 0.25.0. A length-terminated reply that still has text is returned as final_output unchanged, and PR #4247 states 'Existing behavior remains unchanged for length-terminated text'. No issue asks for that case to be flagged. Searched: 'truncated final_output max_tokens', 'finish_reason length text final_output truncated', 'ModelResponse finish_reason', 'incomplete response max_output_tokens final output'.

#### 17. agno: agent-as-tool hands a failed helper run (cut off, or empty) to the lead as an ordinary result

- https://github.com/agno-agi/agno/pull/6386
- https://github.com/agno-agi/agno/issues/11537

> agno PR #6386, body: "This causes the team leader to receive an empty tool result string, making it unaware that the delegated member failed."

> agno#11537, body: "A parent `Team` can then record the partial text as a successful `delegate_task_to_member` result."

Both are open and describe a failed member run reaching the leader as a normal delegation result, but with other triggers: PR #6386 (since 2026-02) is the streaming path dropping the member's error text (it treats the non-streaming behaviour, error text as the tool output, as correct), and #11537 (2026-11-09) is a remote AgentOS member whose stream ends early. A local member whose reply was cut by the token limit or was empty is not reported. Searched: 'delegate_task_to_member error', 'member agent error returned team', 'member empty response team', 'team member failed run status error leader', 'member run error content returned to team leader as response'.

#### 18. agno: runs the tool calls of a response that was cut by the token limit

- https://github.com/agno-agi/agno/pull/6911
- https://github.com/agno-agi/agno/pull/11837
- https://github.com/agno-agi/agno/issues/6910

> agno PR #6911, body: "Tool-call-only responses with `finish_reason=length` are also allowed through (the model produced valid tool calls even if output was cut short)."

> agno PR #11837, body: "A response cut off after some text, or after a tool call, is returned exactly as before."

Truncation handling was reported for the EMPTY reply only (#6910, closed completed 2026-04-07; follow-up PRs #6911 and #11837 are open, the latter by a maintainer, 2026-11-23). Both PRs explicitly keep tool calls of a length-terminated reply executable, so the finding is a stated design choice rather than a known bug. No issue asks for such calls to be rejected. Searched: 'finish_reason length', 'max_tokens truncated tool call', 'truncated tool call arguments', 'tool call executed when finish_reason length'.

#### 29. crewai: delegation loses the task

- https://github.com/crewAIInc/crewAI/issues/7332
- https://github.com/crewAIInc/crewAI/pull/7333

> crewAI#7332, body: "An `Agent` holds a single `agent_executor`, and `create_agent_executor()` mutates that field. Concurrent async tasks race on it and then both invoke it."

> crewAI#7332, body: "The guard looks correct — concurrent entry really would corrupt the state. The problem is that Crew schedules concurrent tasks onto one executor in the first place."

Same root cause and the same error string ('Executor is already running. Cannot invoke the same executor instance concurrently.'), different trigger: two async_execution tasks on one agent, not two delegation tool calls to one coworker in a single model turn. Open since 2026-09-08, confirmed by a third party on 1.15.32; fix PR #7333 ('give each async task its own executor') is open. Whether that PR also covers the delegation path was not checked. Searched: 'Executor is already running', 'parallel delegation', 'delegate work coworker parallel tool calls', 'delegate_work same coworker twice concurrently', 'parallel tool calls delegate Executor already running'.

#### 30. crewai: runs the tool calls of a response that was cut by the token limit

- https://github.com/crewAIInc/crewAI/issues/7013
- https://github.com/crewAIInc/crewAI/issues/8195
- https://github.com/crewAIInc/crewAI/pull/8196

> crewAI#8195, body: "When an agent equipped with a search tool generates malformed tool call parameters (e.g., truncated JSON), the system executes the tool without raising warnings or triggering retries."

#7013 (finish_reason is never acted on outside Bedrock) is the same missing check but is written about truncated text answers; #8195 (closed NOT_PLANNED by the stale bot 2026-11-23; fix PR #8196 open) is about truncated arguments being repaired on the ReAct text path. A complete native tool call in a reply with finish_reason='length' is not reported. Searched: 'finish_reason length', 'max_tokens truncated tool call', 'finish_reason length tool calls executed', 'tool calls executed when response truncated max_tokens'.

#### 39. langgraph: cut-off tool-call markup is returned as the final answer

- https://github.com/langchain-ai/langchain/issues/33504
- https://github.com/langchain-ai/langgraph/issues/6574

> langchain#33504, comment 2026-11-08: "a model reply that has only `invalid_tool_calls` still ends the `create_agent` loop, because `model_to_tools` exits when `tool_calls` is empty"

> langgraph#6574, body: "The `should_continue` node sees no tool calls and routes to END, giving the user no indication that the LLM failed to generate valid JSON."

Same symptom family (the run ends silently on a reply that was not a usable answer) but different trigger: malformed tool-call JSON / Gemini MALFORMED_FUNCTION_CALL, not a reply cut by max_tokens. #33504 is open since 2025-10 (23 comments, a collaborator suggested middleware); #6574 was closed NOT_PLANNED. No issue found that asks for finish_reason='length' to be surfaced as an error or flag by the agent (searched: 'finish_reason length', 'truncated response returned as final answer max_tokens', 'response truncated length silently returned', 'stop_reason max_tokens').

#### 40. langgraph: runs the tool calls of a response that was cut by the token limit

- https://github.com/langchain-ai/langchain/issues/41285

> langchain#41285, comment 2026-10-19: "Both `finish_reason: "length"` and a stream that simply ends (no finish reason, no `[DONE]`) give the same result"

The open report covers cut-off (unparsable) streamed arguments. The finding here is a syntactically complete call in a reply with finish_reason='length' (non-streaming), which no issue describes. Searched both trackers: 'finish_reason length tool call', 'max_tokens truncated tool call executed', 'tool call with finish_reason length should not be executed', 'tool call executed finish_reason length complete arguments' -> nothing closer.

#### 47. lcclassic: runs the tool calls of a response that was cut by the token limit

- https://github.com/langchain-ai/langchain/issues/41285

> langchain#41285, body: "No error or stack trace. The bug is silent: a tool call whose arguments were cut off by the end of the stream comes out as a valid-looking tool call."

Nearest report only: #41285 is the langchain-core streaming path (which AgentExecutor also uses when it streams) and concerns unparsable arguments. A complete call under finish_reason='length' executed by AgentExecutor is not reported. Searched: 'AgentExecutor finish_reason length', 'create_tool_calling_agent max_tokens truncated', 'max_tokens reached tool call still executed', 'tool call with finish_reason length should not be executed'.

#### 48. llamaindex: cut-off tool-call markup is returned as the final answer

- https://github.com/run-llama/llama_index/issues/24348

> llama_index#24348, body: "`FunctionAgent` returns the partial text as the final answer. There is no exception and no retry, so the caller cannot tell a cut-off answer from a complete one."

Same wrong behaviour, different trigger: #24348 (open since 2026-11-20, llama-index-core 0.14.26, no maintainer reply yet) is a stream that ends with NO finish_reason; the finding is a reply the server marks finish_reason='length'. Searched: 'max_tokens truncated response agent final', 'finish_reason length agent' -> nothing for the explicit-length case.

#### 50. llamaindex: runs the tool calls of a response that was cut by the token limit

- https://github.com/run-llama/llama_index/issues/24102
- https://github.com/run-llama/llama_index/pull/24281

> llama_index PR #24281, body: "`get_tool_calls_from_response` now raises a `ValueError` that names the truncation when the response has tool calls and the provider marked it as cut off."

The open issue describes cut-off (unparsable) arguments; a complete call with finish_reason='length' is not reported. The open fix PR #24281 would nevertheless cover it, because it rejects every tool call of a length-terminated reply. Not merged; installed version affected.

#### 54. pydanticai: runs the tool calls of a response that was cut by the token limit

- https://github.com/pydantic/pydantic-ai/issues/12399
- https://github.com/pydantic/pydantic-ai/pull/13125
- https://github.com/pydantic/pydantic-ai/pull/12407

> pydantic-ai#12399, body (maintainer plan): "Cut-off JSON that still validates is accepted. Plain text stays the output."

> pydantic-ai PR #13125, body: "Arguments that parse but that the schema or an output validator rejects keep their retry."

#12399 (opened by a maintainer 2026-11-03, closed completed by PR #12407 on 2026-11-11) is the umbrella issue for replies cut at max_tokens; follow-ups #13125 and #14125 raise IncompleteToolCall only when the arguments do not parse. A complete function-tool call in a length-terminated reply is not reported as a defect; the maintainers' stated scope treats arguments that parse as not cut off, so the finding is close to intended behaviour. Searched: 'finish_reason length tool call', 'IncompleteToolCall', 'check_incomplete_tool_call', 'length finish_reason tool call arguments valid executed anyway'.

#### 61. smolagents: runs the tool calls of a response that was cut by the token limit

- https://github.com/huggingface/smolagents/issues/3131
- https://github.com/huggingface/smolagents/pull/3132
- https://github.com/huggingface/smolagents/issues/3224

> smolagents#3131, body: "`CodeAgent` executes the code block it finds in the model's reply. When the reply is cut off in the middle of that code block, the closing tag is missing."

> smolagents PR #3132, maintainer comment 2026-11-15: "Closing it is not a judgement on the code."

Same idea for the other agent class: #3131 is CodeAgent running a code action from a reply with finish_reason='length'; the finding is ToolCallingAgent running a complete native tool call. #3131 was closed by its reporter after the fix PR #3132 was closed for process reasons (unassigned issue); nothing merged. #3224 (open) is a stream ending early inside final_answer. Searched: 'finish_reason length', 'max_tokens truncated tool call', 'tool call executed when output truncated max_tokens ToolCallingAgent'.

#### 63. strands: agent-as-tool hands a failed helper run (cut off, or empty) to the lead as an ordinary result

- https://github.com/strands-agents/harness-sdk/pull/5165
- https://github.com/strands-agents/harness-sdk/issues/1264

> strands harness-sdk PR #5165, body: "The parent model had no way to tell the helper was blocked, so it misdiagnosed the failure (blamed scoping, reported "no content") instead of retrying or doing the step itself."

> strands harness-sdk PR #5165, body: "Every other stop reason (`end_turn`, `guardrail_intervened`, `limit_*`, `max_tokens`, …) → `success` with `str(result)`, exactly as before."

The tracker moved: strands-agents/sdk-python now redirects to strands-agents/harness-sdk. PR #5165 (merged 2026-10-15) fixed the same class of defect for the separate `subagent` vended tool and only for content_filtered / refusal / cancelled; end_turn with empty text and max_tokens were deliberately left as success, and Agent.as_tool is not touched. #1264 (open) is an orchestrator returning an empty result, a different symptom. Searched: 'as_tool empty', 'agent as tool empty response', 'as_tool max_tokens', 'sub-agent error returned as success', 'AgentAsTool empty result status success', 'sub-agent returned no text agent tool result'.

#### 64. strands: delegation loses the task

- https://github.com/strands-agents/harness-sdk/pull/1932
- https://github.com/strands-agents/harness-sdk/issues/4795
- https://github.com/strands-agents/harness-sdk/pull/4749

> strands harness-sdk PR #1932, review comment: "**Non-blocking acquire** (line 168): Returns error if agent is busy instead of blocking"

> strands harness-sdk PR #1932, review comment: "**Concurrent invocations race condition**: Documented as a known limitation following `GraphNode` pattern."

No issue reports that two calls to one agent tool in a single model turn lose one task. The refusal ('Agent ... is already processing a request') was introduced on purpose and reviewed in the PR that added AgentAsTool (#1932, merged 2026-03-26), so maintainers are likely to read the finding as a known limitation. Related open items: #4795 (TypeScript: the busy flag leaks after an early stream close) and PR #4749 (configurable concurrent-invocation modes, TypeScript). Searched: 'already processing a request', 'as_tool parallel', 'as_tool concurrent', 'ConcurrencyException as_tool', 'AgentAsTool parallel tool calls same agent lock second call error', 'agent as tool busy concurrent tool use same turn', 'same agent tool called twice one turn'.

### not-found

#### 20. autogen: agent-as-tool hands a failed helper run (cut off, or empty) to the lead as an ordinary result

Searched microsoft/autogen: 'finish_reason length', 'finish_reason length tool call', 'Finish reason mismatch', 'max_tokens truncated', 'max_tokens truncated tool call', 'truncated function call arguments', 'truncated response max_tokens AssistantAgent final', 'incomplete response token limit AssistantAgent', 'AgentTool', 'AgentTool truncated', 'AgentTool empty response', 'AgentTool error is_error', 'TaskRunnerTool return_value_as_last_message', 'tool call executed when response truncated by max_tokens'. The AgentTool hits (#6516, #6882, #6934) are about other behaviour (single tool round, TeamTool reuse, strict tools).

#### 21. autogen: runs the tool calls of a response that was cut by the token limit

Searched microsoft/autogen: 'finish_reason length', 'finish_reason length tool call', 'Finish reason mismatch', 'max_tokens truncated', 'max_tokens truncated tool call', 'truncated function call arguments', 'truncated response max_tokens AssistantAgent final', 'incomplete response token limit AssistantAgent', 'AgentTool', 'AgentTool truncated', 'AgentTool empty response', 'AgentTool error is_error', 'TaskRunnerTool return_value_as_last_message', 'tool call executed when response truncated by max_tokens'. finish_reason hits (#5020, #5075, #4213, #8277) are about unknown or missing finish reasons, not about running a tool call from a length-terminated reply. The client code states the overwrite as intended ('We don't rely on choice.finish_reason'), and no issue challenges it.

#### 22. autogen: cut-off tool-call markup is returned as the final answer

Searched microsoft/autogen: 'finish_reason length', 'finish_reason length tool call', 'Finish reason mismatch', 'max_tokens truncated', 'max_tokens truncated tool call', 'truncated function call arguments', 'truncated response max_tokens AssistantAgent final', 'incomplete response token limit AssistantAgent', 'AgentTool', 'AgentTool truncated', 'AgentTool empty response', 'AgentTool error is_error', 'TaskRunnerTool return_value_as_last_message', 'tool call executed when response truncated by max_tokens'. No report that AssistantAgent returns a length-terminated reply as its final TextMessage without a flag.

#### 27. crewai: text that the model wrote next to a tool call is dropped from the history

Searched crewAIInc/crewAI: 'assistant content dropped tool_calls', 'content null tool_calls text lost', 'native tool calling content None', 'assistant message content None when tool calls text discarded history', 'text alongside tool call lost native tool calling', 'model text before tool call dropped', 'assistant text accompanying tool calls is lost content null', 'native tool call message drops model content'. Hits are about other losses (reasoning_content PR #5880, thinking blocks PR #7577, tool-call ids PR #7535, streaming chunks #8775). Nothing about the hard-coded "content": None next to tool_calls (agent_executor.py / agent_utils.py).

#### 28. crewai: agent-as-tool hands a failed helper run (cut off, or empty) to the lead as an ordinary result

Searched crewAIInc/crewAI: 'delegation error returned as result', 'coworker empty response delegation', 'delegated agent failure returned to manager as answer', 'DelegateWorkTool error', 'delegate work tool exception returned as string to manager', 'coworker LLM error delegation result'. Delegation issues found concern coworker-name matching, schema validation and loops, not a failed, cut-off or empty coworker run being handed to the delegating agent as a normal answer.

#### 46. lcclassic: cut-off tool-call markup is returned as the final answer

Searched langchain-ai/langchain: 'AgentExecutor finish_reason length', 'create_tool_calling_agent max_tokens truncated', 'AgentExecutor returns truncated output when max_tokens reached', 'truncated response returned as final answer max_tokens', 'response truncated length silently returned'. Only old unrelated AgentExecutor issues came back. Nearest neighbour is langchain#33504 (create_agent ends silently on invalid_tool_calls), which is the LangGraph runtime, not AgentExecutor.
