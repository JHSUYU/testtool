# Upstream matches, share B

Read-only search of the public issue trackers on 2026-11-25 for 34 findings (owners: haystack, semantickernel, msagent, camel, griptape, langroid, agentscope, ag2, qwenagent, llama33, responses, litellm/responses). Nothing was posted anywhere.

## Counts

| status | findings |
|---|---|
| reported-fixed | 0 |
| reported-open | 7 |
| reported-declined | 0 |
| related | 18 |
| not-found | 9 |

## How the search was done

- Unauthenticated GitHub issue and pull-request search per repository (REST search API and the public issue-search pages), several phrasings per finding: symbol names from the installed sources, error strings, behaviour descriptions. Queries used only technical terms.
- Every cited candidate on a reachable tracker was opened and read (body and comments) before it was classified, and the state of the cited pull requests was checked through the public API. Version statements come from the installed packages under /bulk/agent-serving/venv*/lib/python3.12/site-packages.
- 'Same defect' was applied strictly: same trigger and same wrong behaviour. Where a report shares the root cause but excludes the measured case, the status is 'related' and the note says so.

## Limits

- **microsoft/agent-framework could not be read.** The repository page, its issue search, single issue and PR pages and the REST API all returned HTTP 404 from this host, and the web-fetch tool got 404 as well. The three msagent rows (51, 52, 53) rest on a web-search index and on a comment in the installed source; issue states and texts are unverified. Finding 53 may turn out to be 'reported-fixed' (lead: PR #8305).
- GitHub's search is keyword based. 'not-found' means nothing turned up for the listed queries, not that no report exists.
- For findings 1, 3 and 65 the exact library mechanism behind the measured symptom was not traced, so they were matched on the symptom.

## Overview

| id | owner | mechanism | status | references |
|---|---|---|---|---|
| 1 | responses | own output is not reproduced in the next prompt (re-spelled) | related | vllm-project/vllm#37167, vllm-project/vllm#PR40981 |
| 2 | responses | rejects: Kimi KN tool messages need a resolvable tool name: carry `tool`/`name` | related | vllm-project/vllm#PR68191, vllm-project/vllm#PR50782, vllm-project/vllm#50768 |
| 3 | responses | text emitted next to a tool call is missing from the next prompt | related | vllm-project/vllm#37167, vllm-project/vllm#PR40981 |
| 4 | responses | rejects: No tool calls but found tool output | related | vllm-project/vllm#58647, vllm-project/vllm#PR66383 |
| 5 | llama33 | rejects a history that clients built from server answers: This model only supports single tool-calls at once! | related | vllm-project/vllm#9451, vllm-project/vllm#13978, vllm-project/vllm#25108 |
| 8 | ag2 | agent-as-tool hands a failed helper run (cut off, or empty) to the lead as an ordinary result | not-found | none |
| 9 | ag2 | after a failed turn, later turns of the session keep failing in the client | reported-open | ag2ai/ag2#PR3404 |
| 10 | ag2 | runs the tool calls of a response that was cut by the token limit | not-found | ag2ai/ag2#PR3404 |
| 14 | agentscope | completes cut-off tool-call arguments itself and runs the tool | reported-open | agentscope-ai/agentscope#3194, agentscope-ai/agentscope#PR3195, agentscope-ai/agentscope#PR3880, agentscope-ai/agentscope#2469 |
| 15 | agentscope | cut-off tool-call markup is returned as the final answer | reported-open | agentscope-ai/agentscope#PR2323, agentscope-ai/agentscope#2321 |
| 16 | agentscope | runs the tool calls of a response that was cut by the token limit | related | agentscope-ai/agentscope#3194, agentscope-ai/agentscope#PR2323 |
| 23 | camel | earlier tool rounds are sent in a different order than they happened | reported-open | camel-ai/camel#4340, camel-ai/camel#PR4342 |
| 24 | camel | runs the tool calls of a response that was cut by the token limit | not-found | camel-ai/camel#4338 |
| 25 | camel | stored history is not the log of the server's answers (assistant-turn-missing) | not-found | camel-ai/camel#4366 |
| 26 | camel | cut-off tool-call markup is returned as the final answer | related | camel-ai/camel#4399, camel-ai/camel#PR4400 |
| 32 | griptape | agent-as-tool hands a failed helper run (cut off, or empty) to the lead as an ordinary result | not-found | none |
| 33 | griptape | cut-off tool-call markup is returned as the final answer | related | griptape-ai/griptape#2333, griptape-ai/griptape#PR2336, griptape-ai/griptape#1982 |
| 34 | griptape | runs the tool calls of a response that was cut by the token limit | not-found | griptape-ai/griptape#2333 |
| 35 | haystack | agent-as-tool hands a failed helper run (cut off, or empty) to the lead as an ordinary result | not-found | none |
| 36 | haystack | runs the tool calls of a response that was cut by the token limit | related | deepset-ai/haystack#12300, deepset-ai/haystack#PR12303 |
| 41 | langroid | tool-call arguments in history differ from what the server returned | related | langroid/langroid#649 |
| 42 | langroid | tool calls without results stay in the stored history after a failure | related | langroid/langroid#1063, langroid/langroid#PR1070 |
| 43 | langroid | agent-as-tool hands a failed helper run (cut off, or empty) to the lead as an ordinary result | not-found | none |
| 44 | langroid | cut-off tool-call markup is returned as the final answer | related | langroid/langroid#1291, langroid/langroid#PR1292 |
| 45 | langroid | runs the tool calls of a response that was cut by the token limit | related | langroid/langroid#1291, langroid/langroid#PR1292 |
| 51 | msagent | a streamed assistant turn with text and tool calls is replayed as several messages | related | microsoft/agent-framework#8382, microsoft/agent-framework#PR8405 |
| 52 | msagent | agent-as-tool hands a failed helper run (cut off, or empty) to the lead as an ordinary result | related | microsoft/agent-framework#8950 |
| 53 | msagent | runs the tool calls of a response that was cut by the token limit | related | microsoft/agent-framework#PR8305, microsoft/agent-framework#PR5211 |
| 55 | qwenagent | tool results are sent without the id of their call | reported-open | QwenLM/Qwen-Agent#PR917 |
| 56 | qwenagent | an extra model call after an empty model turn | reported-open | QwenLM/Qwen-Agent#645, QwenLM/Qwen-Agent#PR988 |
| 57 | semantickernel | text that the model wrote next to a tool call is dropped from the history | reported-open | microsoft/semantic-kernel#PR14839, microsoft/semantic-kernel#PR14019 |
| 58 | semantickernel | agent-as-tool hands a failed helper run (cut off, or empty) to the lead as an ordinary result | not-found | none |
| 59 | semantickernel | runs the tool calls of a response that was cut by the token limit | related | microsoft/semantic-kernel#14723, microsoft/semantic-kernel#PR14724 |
| 65 | litellm/responses | own output is not reproduced in the next prompt (re-spelled) | related | BerriAI/litellm#53159, BerriAI/litellm#23105, BerriAI/litellm#PR23116 |

## Details

### 1. responses: own output is not reproduced in the next prompt (re-spelled)

Status: **related**

References:
- https://github.com/vllm-project/vllm/issues/37167
- https://github.com/vllm-project/vllm/pull/40981

Quoted:
> Keeping reasoning/content messages separate from tool calls (and thus individually rendered) leads to subtle issues

> content and tool calls each rendered separately in their own <|im_start|> <|im_end|> blocks

#37167 (2026-03) reports that the non-Harmony /v1/responses path rebuilt one assistant turn as several chat messages; a maintainer acknowledged it ('thanks for catching this bug!'), the issue was auto-closed as stale (not planned) on 2026-08-29 and fix PR #40981 was closed without merge on 2026-09-27. The installed vllm 0.34.0 nevertheless merges reasoning / text / function_call items into the previous assistant message (entrypoints/openai/responses/utils.py, _construct_message_from_response_item), so the general defect of #37167 is gone there. What the tool still sees (streaming only, two formats, a turn with two calls split after the first call) is a residue that no issue describes. Same area, not the same trigger. Searched: construct_chat_messages_with_tool_call, _construct_message_from_response_item, 'responses parallel function_call separate assistant messages', 'responses streaming message item between function_call'.

### 2. responses: rejects: Kimi KN tool messages need a resolvable tool name: carry `tool`/`name`

Status: **related**

References:
- https://github.com/vllm-project/vllm/pull/68191
- https://github.com/vllm-project/vllm/pull/50782
- https://github.com/vllm-project/vllm/issues/50768

Quoted:
> A tool message that nothing can name returns 400 BadRequestError

> No existing issue describes this failure.

The exact error text only occurs in open PR #68191 (2026-11-17), which is about /v1/chat/completions in the Rust frontend: Kimi K3 tool results whose tool_call_id does not match and that carry no name used to give a 500; the PR resolves them by name or call order and makes the unresolvable case a 400. So the 400 is the intended answer there, and the PR does not mention /v1/responses, where function_call_output items never carry a tool name. #50768 / PR #50782 (open) concern Kimi tool-call ids across a Responses multi-turn round trip (Kimi K2 family), a neighbouring problem. Nobody reports a Responses history built from the server's own output items being rejected with this message. Searched: the quoted error string, 'Kimi K3 responses function_call_output', 'responses function_call_output tool message name'.

### 3. responses: text emitted next to a tool call is missing from the next prompt

Status: **related**

References:
- https://github.com/vllm-project/vllm/issues/37167
- https://github.com/vllm-project/vllm/pull/40981

Quoted:
> Most often, e.g., after 5 to 15 successful tool calls, a final message is generated that ends the agent turn prematurely

> regular tool call items and/or normal content messages remain separated

Same reference as finding 1: #37167 is about text and tool calls of one turn being rendered as separate assistant messages by /v1/responses. It does not report text that disappears from the prompt, and 0.34.0 already contains merge logic. No issue found for text lost next to a function call (searched: 'responses API assistant text before function_call dropped next turn', 'responses assistant content tool call separate assistant message', 'responses API function_call history text dropped'). Nearby but different: #43244 (previous_response_id drops function_call items from the stored context, open).

### 4. responses: rejects: No tool calls but found tool output

Status: **related**

References:
- https://github.com/vllm-project/vllm/issues/58647
- https://github.com/vllm-project/vllm/pull/66383

Quoted:
> 400 on Qwen3.5/3.6/3.8 (`Unexpected item type in content`) and DeepSeek-V3.2 (`No tool calls but found tool output`)

> non-Harmony Responses, batched chat and Anthropic Messages let the same input through

The error string appears once in the tracker: RFC #58647 (open), row 7, where the /v1/messages (Anthropic) adapter produces an extra tool message and the DeepSeek-V3.2 encoder rejects it. That is another endpoint and another cause. Open PR #66383 wants every surface, /v1/responses included, to reject tool results without a matching call before rendering. No issue reports /v1/responses turning a history made of its own output items into one that the DeepSeek-V3.2 encoder rejects (searched: the quoted string, 'DeepSeek V3.2 responses tool output', 'deepseek v3.2 found tool output').

### 5. llama33: rejects a history that clients built from server answers: This model only supports single tool-calls at once!

Status: **related**

References:
- https://github.com/vllm-project/vllm/issues/9451
- https://github.com/vllm-project/vllm/issues/13978
- https://github.com/vllm-project/vllm/issues/25108

Quoted:
> Even if I wanted to do a posterior call to the model using the three tool calls at the same time, it will complain with an error of: ... 'This model only supports single tool-calls at once!'

> Once #26233 merges, parallel_tool_calls=False will work with vLLM

Closest match of the vLLM group. #9451 (2024-10, 22 comments) quotes the same 400 for a history with several tool calls in one assistant turn, there produced by the Llama server itself. It was filed as a feature request (honour parallel_tool_calls) and closed as completed on 2025-11-25 after #26233 made parallel_tool_calls=false cut the answer to one call. The template check itself was never changed, and that mitigation does not cover the trigger measured here, a history whose two-call turn came from another backend; vllm 0.34.0 still answers 400. #13978 (same template line, trigger tool_calls=[]) and #25108 (same message in plain multi-turn `vllm chat`) were both closed as not planned (stale). Kept at 'related' because trigger and requested fix differ; a reviewer may reasonably read #9451 as a prior report of the symptom.

### 8. ag2: agent-as-tool hands a failed helper run (cut off, or empty) to the lead as an ordinary result

Status: **not-found**

Nothing about Agent.as_tool / subagent_tool returning a cut-off or empty sub-agent reply as a normal tool result. Searched: 'as_tool', 'subagent_tool', 'subagent empty', 'as_tool subagent finish_reason', 'subagent_tool empty reply', 'finish_reason', 'truncated'. Hits were about other things (#3021 MemoryStream passed to as_tool does not capture sub-agent events; #3565 TaskInject under parallel tool calls).

### 9. ag2: after a failed turn, later turns of the session keep failing in the client

Status: **reported-open**

References:
- https://github.com/ag2ai/ag2/pull/3404

Quoted:
> The next request then crashes while the history is being converted for the provider, because the mappers parse the stored string again

> The JSONDecodeError escapes convert_messages, so the conversation can't continue and the model never sees the tool error it should recover from.

Same trigger (a tool call cut off by max_tokens leaves truncated JSON in ToolCallEvent.arguments) and same wrong behaviour (every later request raises JSONDecodeError while the history is converted; json.loads / json.dumps(serialized_arguments) for Anthropic, Gemini, Bedrock, Ollama, OpenAI, DashScope). Reported only as a pull request, open since 2026-10-11 ('Related issue number: N/A (no existing issue found)'); a reviewer reproduced it independently. Not merged: the installed ag2 1.3.4 has neither safe_serialized_arguments nor safe_arguments_string.

### 10. ag2: runs the tool calls of a response that was cut by the token limit

Status: **not-found**

References:
- https://github.com/ag2ai/ag2/pull/3404

No report that a syntactically complete tool call is run although the response ended with finish_reason 'length'. PR #3404 (see finding 9) only deals with calls whose arguments are invalid JSON. Searched: 'finish_reason', 'finish_reason length tool call', 'length tool call', 'max_tokens', 'truncated', 'truncated tool call max_tokens'.

### 14. agentscope: completes cut-off tool-call arguments itself and runs the tool

Status: **reported-open**

References:
- https://github.com/agentscope-ai/agentscope/issues/3194
- https://github.com/agentscope-ai/agentscope/pull/3195
- https://github.com/agentscope-ai/agentscope/pull/3880
- https://github.com/agentscope-ai/agentscope/issues/2469

Quoted:
> AgentScope's existing JSON repair can turn that into syntactically valid JSON

> The repair restores JSON syntax, but it cannot recover the content that the model had not generated.

Exact match: #3194 (open since 2026-10-09) describes a response stopped by the output limit inside tool arguments, the repair (_json_loads_with_repair) closing the string and the tool running with the partial value. Two fix PRs are open (#3195 since 2026-10-09, #3880 since 2026-11-09); both add an opt-in guard ReActConfig(reject_truncated_tool_call=True) that is off by default. Nothing merged: the installed agentscope 2.0.7.post1 has no such option. Maintainers earlier chose repair on purpose (#2496 'apply schema-guided repair to tool arguments', merged). #2469 (open) is the neighbouring report that the truncated JSON also stays in history and breaks later turns on strict backends.

### 15. agentscope: cut-off tool-call markup is returned as the final answer

Status: **reported-open**

References:
- https://github.com/agentscope-ai/agentscope/pull/2323
- https://github.com/agentscope-ai/agentscope/issues/2321

Quoted:
> When an upstream model stops because it reaches its output token limit, AgentScope currently loses the provider's termination reason and reports the response as completed.

> This makes truncated responses indistinguishable from normally completed responses.

PR #2323 (open since 2026-08-14, 'Fixes #2321') states the defect in the same terms: a reply cut by the token limit ends as a completed reply with no signal. The linked user issue #2321 (open, marked stale 2026-10-15) is short and vague (the agent's answer stops abruptly with no hint once the output is long), so the match rests on the PR text. Not merged; the installed 2.0.7.post1 has no length / max_tokens finished reason.

### 16. agentscope: runs the tool calls of a response that was cut by the token limit

Status: **related**

References:
- https://github.com/agentscope-ai/agentscope/issues/3194
- https://github.com/agentscope-ai/agentscope/pull/2323

Quoted:
> This behavior should not: ... reject tool arguments that are valid JSON

> Earlier complete tool calls in the same response should still run

The finish reason being ignored is reported (#3194, PR #2323), but the case measured here, a complete and valid tool call in a response that ended with finish_reason 'length', is explicitly left running by #3194 and its PRs. PR #2323 would stop the loop after any max-token stop, which may cover it, but it does not describe this case. No issue asks for complete calls of a length-terminated response to be withheld.

### 23. camel: earlier tool rounds are sent in a different order than they happened

Status: **reported-open**

References:
- https://github.com/camel-ai/camel/issues/4340
- https://github.com/camel-ai/camel/pull/4342

Quoted:
> preprocess_messages reorders multi-round tool history.

> That splices the turn's answer between tool round 1 and round 2, and round 2 then follows the answer it produced.

Exact match, filed 2026-09-18 against master 8c791b7 and still open: the flush gate in BaseModelBackend.preprocess_messages (camel/models/base_model.py) emits only one buffered assistant tool_calls message before a plain message, so later tool rounds of a turn land behind the turn's final answer on every backend. Fix PR #4342 is open. The installed camel-ai 0.2.90 shows the defect.

### 24. camel: runs the tool calls of a response that was cut by the token limit

Status: **not-found**

References:
- https://github.com/camel-ai/camel/issues/4338

No report that ChatAgent runs a complete tool call from a response with finish_reason 'length'. The finish_reason issues found are all about provider adapters mapping stop reasons (#4215, #4261, #4266, #4201, #4213; all closed as completed). Nearest: #4338 (truncated or empty tool-call arguments raise JSONDecodeError in non-streaming mode), closed as not planned with the maintainer comment that surfacing the error is expected behaviour; different trigger. Searched: 'finish_reason length tool call', 'finish_reason length ChatAgent', 'truncated tool call executed', 'max_tokens tool call', 'truncated tool call max_tokens'.

### 25. camel: stored history is not the log of the server's answers (assistant-turn-missing)

Status: **not-found**

References:
- https://github.com/camel-ai/camel/issues/4366

No report that a streamed model turn that is empty or cut off is missing from the agent's memory afterwards. Nearest: #4366 (open), streaming ChatAgent silently drops tool calls whose name is not a registered tool; different trigger. Searched: 'streaming memory assistant message missing', 'streaming memory record', 'streaming empty response memory record', 'stream empty response', 'empty content memory assistant message'.

### 26. camel: cut-off tool-call markup is returned as the final answer

Status: **related**

References:
- https://github.com/camel-ai/camel/issues/4399
- https://github.com/camel-ai/camel/pull/4400

Quoted:
> the streaming chunk-processing paths never read self.response_terminators and hard-code terminated=False in the final ChatAgentResponse

#4399 (open, PR #4400 open) is about the same code path, the streaming branch of ChatAgent not reporting how a step ended, but its trigger is response_terminators being ignored, not a model answer cut by max_tokens being returned as the final answer with finish reason 'stop'. Nothing found for that (searched: 'streaming finish_reason', 'finish_reasons streaming', 'streaming truncated', 'streaming finish_reason termination_reasons').

### 32. griptape: agent-as-tool hands a failed helper run (cut off, or empty) to the lead as an ordinary result

Status: **not-found**

No report about StructureRunTool / LocalStructureRunDriver returning a cut-off or empty helper output to the calling agent as a normal result. Searched: 'StructureRunTool', 'StructureRunTool ErrorArtifact', 'StructureRunTool error output', 'StructureRunTool empty output', 'LocalStructureRunDriver', 'StructureRunTask error', 'ErrorArtifact structure'. Hits: #767 (the PR adding the tool), #1659 (stream cutting out early with multiple agents, closed), #863 / #1071 (ErrorArtifact handling in pipelines and memory, closed); none is this.

### 33. griptape: cut-off tool-call markup is returned as the final answer

Status: **related**

References:
- https://github.com/griptape-ai/griptape/issues/2333
- https://github.com/griptape-ai/griptape/pull/2336
- https://github.com/griptape-ai/griptape/issues/1982

Quoted:
> Nothing in the return value or the logs at default level indicates that the output was cut off.

> A truncated answer is indistinguishable from a complete one.

Same wrong behaviour, but reported for AnthropicPromptDriver (stop_reason 'max_tokens' dropped); #2333 is open since 2026-09-10 with PR #2336 open, and the older #1982 (open) asks for logging when max_tokens is hit. A commenter adds that AmazonBedrockPromptDriver does the same. Nobody mentions OpenAiChatPromptDriver / finish_reason 'length', which is the driver measured here. Searched: 'finish_reason', 'max_tokens truncated', 'truncated', 'incomplete response token limit', 'OpenAiChatPromptDriver finish_reason'.

### 34. griptape: runs the tool calls of a response that was cut by the token limit

Status: **not-found**

References:
- https://github.com/griptape-ai/griptape/issues/2333

No report that tool calls of a response with finish_reason 'length' are run. #2333 (see finding 33) is about a dropped stop reason for text answers of the Anthropic driver and does not mention tool calls. Searched: 'finish_reason', 'truncated tool call', 'tool call max_tokens', 'length tool'.

### 35. haystack: agent-as-tool hands a failed helper run (cut off, or empty) to the lead as an ordinary result

Status: **not-found**

No report that AgentTool / an Agent wrapped as ComponentTool hands an empty helper answer to the lead as an ordinary tool result. Searched: 'AgentTool', 'AgentTool empty result', 'AgentTool last message empty', 'ComponentTool Agent empty', 'sub-agent empty', 'agent as tool empty reply last message', 'agent tool error result'. AgentTool is recent (#12186, merged 2026-07-29); its issues (#13800 schema overrides state-mapped conversation, #12890 exit_reason with parallel tool calls) are about other things.

### 36. haystack: runs the tool calls of a response that was cut by the token limit

Status: **related**

References:
- https://github.com/deepset-ai/haystack/issues/12300
- https://github.com/deepset-ai/haystack/pull/12303

Quoted:
> Treat a tool-call-free assistant reply with that finish reason as a text Agent exit, while retaining the retry behavior for other empty replies

#12300 (closed as completed, fixed by #12303, merged) made the Agent look at finish_reason 'length', but only to stop retrying an empty, tool-call-free reply. A reply that was cut by the limit and still carries a complete tool call is not covered by the issue or the fix, and the installed haystack-ai 3.5.0 (which should contain #12303; the issue was filed against 2.31.0) still runs the call. Searched: 'finish_reason length tool call', 'finish_reason length tool_calls', 'truncated tool call', 'max_tokens tool call', 'length tool calls executed', 'incomplete tool call arguments'.

### 41. langroid: tool-call arguments in history differ from what the server returned

Status: **related**

References:
- https://github.com/langroid/langroid/issues/649

Quoted:
> you MUST include a `request` field and set it equal to the FUNCTION/TOOL NAME you intend to use

> the function definition actually lacks the request parameter

#649 (2024-12, closed, 'fixed in #652') is about the same `request` field in native function-calling mode, but its complaint is the system-prompt instruction, not that Langroid writes "request" into the arguments of the assistant tool call it sends back to the server. No issue found for that. Searched: '"request" field tool call arguments', 'request field arguments', 'tool arguments request field message history'.

### 42. langroid: tool calls without results stay in the stored history after a failure

Status: **related**

References:
- https://github.com/langroid/langroid/issues/1063
- https://github.com/langroid/langroid/pull/1070

Quoted:
> its tool_call_id never got there, self.oai_tool_calls kept the call pending forever

#1063 (closed as completed, fixed by #1070, merged 2026-07-25) has the same end state, a tool call left without its result in the history, but a different trigger: a tool that returns an empty result, not a tool that raises. Nothing found for the exception path. Searched: 'tool exception history', 'tool exception tool_call_id history', 'dangling tool call', 'orphan tool', 'handler exception tool_call', 'tool_calls must be followed by tool messages', 'tool call history after error'.

### 43. langroid: agent-as-tool hands a failed helper run (cut off, or empty) to the lead as an ordinary result

Status: **not-found**

No report that a sub-task whose run was cut off or empty comes back to the parent task as an ordinary result. Searched: 'sub-task empty result', 'empty result sub-task', 'sub-task result None', 'DONE empty content'. Hits (#666 tool usage in multi-turn dialogues, #1263 routing parse) are unrelated.

### 44. langroid: cut-off tool-call markup is returned as the final answer

Status: **related**

References:
- https://github.com/langroid/langroid/issues/1291
- https://github.com/langroid/langroid/pull/1292

Quoted:
> finish_reason is available on ChatDocument.metadata, but in the agent code the only value I found being checked is "content_filter"

#1291 / #1292 (see finding 45) cover native tool calls with cut-off arguments. The case here, a cut-off answer that arrives as plain text (the backend's parser left the unfinished call markup in content) and becomes the task's final answer, is not reported. Searched: 'finish_reason', 'finish_reason length', 'truncated response', 'truncated', 'length final answer'.

### 45. langroid: runs the tool calls of a response that was cut by the token limit

Status: **related**

References:
- https://github.com/langroid/langroid/issues/1291
- https://github.com/langroid/langroid/pull/1292

Quoted:
> What still runs: A complete tool call in a response that hit the limit afterwards (finish_reason="length" with whole arguments).

> A truncated call is discarded instead of executed.

#1291 (2026-11-12, closed as completed) reports the neighbouring defect, cut-off arguments completed by json_repair and executed; PR #1292 (merged 2026-11-14) fixes it and the installed langroid 0.70.4 contains the fix (_args_truncated in language_models/openai_gpt.py). The same PR states that a complete tool call in a response ended by the limit still runs, which is exactly what the tool measures. So this behaviour is known to the maintainer and was kept on purpose, although nobody filed it as a defect.

### 51. msagent: a streamed assistant turn with text and tool calls is replayed as several messages

Status: **related**

References:
- https://github.com/microsoft/agent-framework/issues/8382
- https://github.com/microsoft/agent-framework/pull/8405

Quoted:
> [comment in the installed agent_framework_openai/_chat_completion_client.py, citing issues/8382] Text and tool calls from one assistant turn belong in a single Chat Completions message

The tracker could not be read: github.com/microsoft/agent-framework (repository page, issue search, single issue/PR pages) and the REST API all returned HTTP 404 from this host on 2026-11-25, also through the web-fetch tool. Leads come from a web-search index only. The installed source itself cites issue #8382 in _build_openai_messages and merges adjacent text and function_call contents of one turn into one assistant dict; a web-search summary names PR #8405 ('preserve reasoning_content on tool-call follow-up messages') as that fix. So the split of a turn into two assistant messages was reported and is fixed in agent-framework-openai 1.18.2, yet the tool still sees a streamed turn replayed as several messages with that version; that residue (for instance text_reasoning content is still emitted as a message of its own) is not known to be reported. Issue state and text could not be read first-hand.

### 52. msagent: agent-as-tool hands a failed helper run (cut off, or empty) to the lead as an ordinary result

Status: **related**

References:
- https://github.com/microsoft/agent-framework/issues/8950

Quoted:
> [web-search snippet, not verified] a paused WorkflowAgent child ... the tool returns an empty text result to the parent model as a success

The tracker could not be read: github.com/microsoft/agent-framework (repository page, issue search, single issue/PR pages) and the REST API all returned HTTP 404 from this host on 2026-11-25, also through the web-fetch tool. Leads come from a web-search index only. Web search returned issue #8950 'Python: Remove Agent.as_tool() in vNext', whose snippet lists weaknesses of the wrapper: it returns only final_response.text, and a paused WorkflowAgent child comes back as an empty, successful tool result. Same wrapper and a similar outcome, but the trigger is a paused workflow child, not a helper whose model answer was cut off or empty. State unknown. Needs a manual check once the tracker is reachable.

### 53. msagent: runs the tool calls of a response that was cut by the token limit

Status: **related**

References:
- https://github.com/microsoft/agent-framework/pull/8305
- https://github.com/microsoft/agent-framework/pull/5211

Quoted:
> [web-search snippet, not verified] makes finish_reason="tool_calls" the requirement before local function calls run

The tracker could not be read: github.com/microsoft/agent-framework (repository page, issue search, single issue/PR pages) and the REST API all returned HTTP 404 from this host on 2026-11-25, also through the web-fetch tool. Leads come from a web-search index only. One web search returned PR #8305 'Python: [BREAKING] Require committed finish reason for tool calls', summarised as: incomplete or cut-off call streams should no longer trigger local side effects. If that summary is right this is the same defect and it has a maintainer fix; a second search could not find the PR again, so title, state and release are unconfirmed. The installed agent-framework-core 1.26.0 has no finish_reason check in the function invocation loop (agent_framework/_tools.py), so the change is either unmerged or newer. PR #5211 only added finish_reason to AgentResponse. Treat as a lead that needs a manual check, possibly 'reported-fixed'.

### 55. qwenagent: tool results are sent without the id of their call

Status: **reported-open**

References:
- https://github.com/QwenLM/Qwen-Agent/pull/917

Quoted:
> For a tool result (role function), it set the field id on the resulting role="tool" message

> id is not a recognized field, so the tool result is not matched to its call (and OpenAI-compatible servers reject the request).

Exact match, reported as a pull request that has been open since 2026-07-10 without maintainer action: _conv_qwen_agent_messages_to_oai writes `id` instead of `tool_call_id` on role 'tool' messages when use_raw_api=True. Not merged; the string tool_call_id does not occur in the installed qwen-agent 0.0.34. Related open report: #1029 / PR #1031 (duplicate tool_call ids for parallel calls).

### 56. qwenagent: an extra model call after an empty model turn

Status: **reported-open**

References:
- https://github.com/QwenLM/Qwen-Agent/issues/645
- https://github.com/QwenLM/Qwen-Agent/pull/988

Quoted:
> the loop will keep running with empty output until num_llm_calls_available == 0

> With the default MAX_LLM_CALL_PER_RUN=20, an empty first round makes 20 identical model requests before returning [].

Exact match: #645 (open since 2025-07-14) reports that an empty model answer does not end FnCallAgent._run and the model is called again; PR #988 (open since 2026-10-03) gives the root cause (the break sits inside `if output:`) and a fix. Not merged; the installed 0.0.34 still has that loop (agents/fncall_agent.py). #982 / PR #983 are the sibling report for ReActChat.

### 57. semantickernel: text that the model wrote next to a tool call is dropped from the history

Status: **reported-open**

References:
- https://github.com/microsoft/semantic-kernel/pull/14839
- https://github.com/microsoft/semantic-kernel/pull/14019

Quoted:
> ChatMessageContent.to_dict() serializes only tool_calls for an assistant message that contains any FunctionCallContent

> so the model no longer sees what it said in the turn that called a tool

Exact match, reported as a pull request opened 2026-11-20 and still open: the OpenAI / Azure OpenAI connectors build the request from to_dict(), which drops the text of an assistant message that also has function calls. The installed semantic-kernel 1.47.0 has that code (contents/chat_message_content.py, to_dict). No separate issue was found. PR #14019 (open since 2026-05) is a different matter: the same text is not returned to the caller in non-streaming mode.

### 58. semantickernel: agent-as-tool hands a failed helper run (cut off, or empty) to the lead as an ordinary result

Status: **not-found**

No report that an agent used as a plugin (agent-as-kernel-function) returns a cut-off or empty reply to the calling agent as a normal function result. Searched: 'python agent as plugin', 'python agent plugin truncated', 'python agent as plugin finish_reason', 'python agent as plugin error', 'python agent plugin empty response function result', 'python ChatCompletionAgent plugin response empty'.

### 59. semantickernel: runs the tool calls of a response that was cut by the token limit

Status: **related**

References:
- https://github.com/microsoft/semantic-kernel/issues/14723
- https://github.com/microsoft/semantic-kernel/pull/14724

Quoted:
> ChatCompletionClientBase runs a tool call without looking at finish_reason.

> a call that finished writing its arguments runs even if the reply was cut off afterwards

#14723 (open since 2026-11-05, PR #14724 open) names the same root cause but a narrower trigger: the reply is cut right after the tool name, the arguments are empty and the function runs with its defaults. The reporter asks that everything else keep its behaviour and lists the case measured here, a complete call in a reply that was cut afterwards, as one that should still run. So the measured behaviour is known and not treated as a defect in that thread.

### 65. litellm/responses: own output is not reproduced in the next prompt (re-spelled)

Status: **related**

References:
- https://github.com/BerriAI/litellm/issues/53159
- https://github.com/BerriAI/litellm/issues/23105
- https://github.com/BerriAI/litellm/pull/23116

Quoted:
> some responses with 2 or more parallel tool calls reach the client with tool-call ids and names, but with no arguments

> Multi-turn tool calling through the Responses API (/v1/responses) fails ... The failure occurs on the 2nd+ tool call turn

Both references are about parallel function calls on LiteLLM's Responses paths, but on the translation bridges: #53159 (closed as completed 2026-11) is the chat-completions-over-Responses bridge losing arguments of streamed parallel calls; #23105 (closed, fixed by #23116 in 2026-03) is the Responses-to-chat bridge not merging parallel function_call items into one assistant message. The configuration measured here uses the native hosted_vllm Responses route (llms/hosted_vllm/responses/transformation.py forwards to the server's /v1/responses) in streaming mode, and no issue describes that route changing a turn with parallel calls. Open PR #54087 (repair provider stream quirks on Responses streams) touches the same stream code without mentioning it. Searched: 'hosted_vllm responses', 'responses API streaming parallel function calls', 'responses streaming function_call split', 'responses stream parallel function_call order', 'responses passthrough streaming item id', 'vllm responses streaming tool'.

