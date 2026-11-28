# Agent-framework end of the chain: issue records

Slice: bugs where what the agent runtime does *dynamically* (multi-turn loops, delegation, handoffs, parallel tools, compaction, retries, interrupts) produces a request/history that breaks or silently misbehaves at the model-serving boundary.

Collected 2026-11-22.

## Method and caveats (read before citing)

- **How found.** GitHub issue search (HTML search pages, per repo, ~85 queries) for candidates; then every record below was fetched as its GitHub issue page and parsed (issue body, state, linked/closing PRs, first 3-5 comments, plus keyword-context extraction on long threads). No REST API search calls were needed.
- **Reading depth.** 99 issues/PRs were opened and read. Long bodies were read as head (~1.5-2 KB) plus keyword contexts, and long comment threads as the first 3-5 comments, so *late-thread resolutions may be missing*. Where the root cause comes from the reporter rather than a maintainer, the record says so.
- **No title-only records.** Everything listed was opened. Issues seen only in search listings are mentioned in "Patterns" only where explicitly tagged `[title only]`.
- **Repo renames.** `sst/opencode` now redirects to `anomalyco/opencode`, `block/goose` to `aaif-goose/goose`, `All-Hands-AI/OpenHands` to `OpenHands/OpenHands`. URLs below use the names from the task brief; they redirect.
- **Threat to validity: synthetic reports.** A large share of 2026 reports in `openai-agents-python`, `langchain`, `adk-python`, `smolagents`, `crewAI`, `agno` are agent-assisted, found by source inspection or offline scripted-model probes, and never observed against a live backend. Reporters often say so, and maintainers increasingly close on that basis. Records flag this as **[offline probe]** vs **[observed live]**. For a quantitative study, treat the two populations separately.
- **Symptom classes used:** crash/5xx · 4xx rejection · hang/infinite loop · SILENT corruption/silent stop · cost blow-up · quality degradation. "Poisoned session" = the 4xx repeats on every later turn because the bad history is persisted.

---

## A. History shape broken by trimming / summarization / windowing

### 1. `langchain-ai/langchain#33245` — `trim_messages` returning invalid messages history
- https://github.com/langchain-ai/langchain/issues/33245 · OPEN · 2025-10-03 (fix PR #33265 closed unmerged; #35313 open)
- **Chain:** LangChain/LangGraph agent → `trim_messages(strategy="last")` → any chat-completions provider.
- **Trigger / history:** trimming a growing history by count/tokens; the result starts with `ToolMessage(tool_call_id="abc123")` whose `AIMessage(tool_calls)` was cut. With `end_on=("human","tool")` a second repro still yields `[ToolMessage(tool1), AIMessage(tool2), ToolMessage(tool2), HumanMessage]`.
- **Symptom:** 4xx rejection on the next model call (not shown live in the issue; reproduced as shape on core 0.3.77 through 1.6.0).
- **Root cause / blame:** `_last_max_tokens` reverses, trims from the front, reverses back, with no pairing awareness. Disputed: maintainers ask whether callers should pass `start_on`/`end_on`; a later commenter calls it "a documentation gap rather than a defect".
- **Quote (maintainer on PR #33265):** "I'm basically wondering whetherthis is a bug vs. a devx issue"
- **Check:** property test: for every cut point of a valid trace, output of the trimmer must satisfy the tool-pairing invariant.

### 2. `langchain-ai/langchain#38352` — SummarizationMiddleware._find_safe_cutoff_point preserves orphan ToolMessages
- https://github.com/langchain-ai/langchain/issues/38352 · OPEN · 2026-06-22 (five fix PRs closed, at least one auto-closed by the repo's assignment policy; #39269 open)
- **Chain:** `create_agent` + `SummarizationMiddleware` → provider.
- **Trigger / history:** summarization fires mid-run; the kept window contains a `ToolMessage` for call `X` while the `AIMessage` that issued `X` was summarized away (mixed case: one matching call, one orphan).
- **Symptom:** 4xx rejection on next call. **[offline probe]**
- **Root cause / blame:** the "safe cutoff" search stops at the first matching tool call instead of checking all. Framework bug; a dedicated safety function exists and is still wrong.
- **Quote:** "`_find_safe_cutoff_point` currently short-circuits when *any* tool call matches. In a mixed-orphan scenario, the search stops too early"
- **Check:** same cut-point property test as #1; a history validator at the send boundary.

### 3. `microsoft/autogen#7955` — TokenLimitedChatCompletionContext can orphan a FunctionExecutionResultMessage
- https://github.com/microsoft/autogen/issues/7955 · OPEN · 2026-07-14 (several PRs, none merged at read time)
- **Chain:** AutoGen `AssistantAgent` → `TokenLimitedChatCompletionContext.get_messages()` → model client.
- **Trigger / history:** token-limit truncation repeatedly pops the message at `len(messages)//2`; removes an `AssistantMessage` holding `FunctionCall`s while its result stays elsewhere in the list.
- **Symptom:** 4xx rejection. **[offline probe]**
- **Root cause / blame:** middle-pop eviction with a single repair check only for index 0. Framework.
- **Quote:** "the returned message list has a tool result with no matching tool call anywhere in it."
- **Check:** pairing invariant over output of every model-context class under random token limits.

### 4. `RooCodeInc/Roo-Code#11029` — LLM request rejected: unexpected tool_use_id in tool_result blocks
- https://github.com/RooCodeInc/Roo-Code/issues/11029 · OPEN · 2026-01-27 (PR #11030 open)
- **Chain:** Roo Code task loop → sliding-window truncation → Anthropic Messages API.
- **Trigger / history:** long task (error at `messages.98`); truncation removed an assistant `tool_use` but kept the user `tool_result`.
- **Symptom:** 4xx rejection, poisoned session (same id on every retry). **[observed live]**
- **Root cause / blame:** `getEffectiveApiHistory()` no-summary path did not filter orphan `tool_result` blocks (bot analysis, confirmed by the reporter's PR). Framework.
- **Quote:** "unexpected tool_use_id found in tool_result blocks: toolu_0114eUeLnM3d16LHL9X69Y92. Each tool_result block must have a corresponding tool_use block in the previous message."
- **Check:** send-boundary validator; truncation property test.

### 5. `continuedev/continue#13383` — compileChatMessages prunes the user turn out of a tool loop; Ollama returns 500
- https://github.com/continuedev/continue/issues/13383 · OPEN · 2026-10-15
- **Chain:** Continue agent mode → `compileChatMessages` pruning → Ollama `/v1` (qwen renderer `validateMessages`).
- **Trigger / history:** long tool loop exceeds `contextLength`; pruning protects system + trailing tool sequence and drops from the front, so the opening `user` turn goes first: `[system, assistant(tool_calls), tool, …]`.
- **Symptom:** crash/5xx (`no user query found in messages`), session dead until manual compaction; independent of the 500, quality degradation (model keeps calling tools without the task).
- **Root cause / blame:** pruning policy ignores a template-level requirement that a user message exists. Disputed across layers: Ollama's own truncation can produce the same shape (ollama#17778) and its maintainer says the client should manage the list.
- **Quote:** "The request then reaches the provider as `[system, assistant(tool_calls), tool, …]` with no user message."
- **Check:** per-template well-formedness invariant ("at least one user turn survives pruning"); replay pruned histories against each backend's template.

### 6. `openai/openai-agents-python#5507` — SessionSettings(limit=N) window can start inside a reasoning response
- https://github.com/openai/openai-agents-python/issues/5507 · OPEN · 2026-11-04
- **Chain:** Agents SDK `Session` with `limit=N` → Responses API (reasoning models).
- **Trigger / history:** conversation outgrows the item-count window; the cut lands after a `reasoning` item, so `msg_1` or `fc_…` is sent without its `rs_…`.
- **Symptom:** 4xx rejection, intermittent by cut position. **[offline probe of request shape; error text is the documented Responses rule]**
- **Root cause / blame:** `prepare_input_with_session` passes the `get_items(limit)` slice through. An earlier fix (#4322) repaired only the tool-call half of the same window problem.
- **Quote:** "Once a conversation outgrows the limit, roughly one turn in five fails, depending on where the cut lands."
- **Check:** slide the window over every offset of a recorded reasoning+tool trace and validate adjacency rules (reasoning→output, call→output).

### 7. `langchain-ai/langchain#34794` — SummarizationMiddleware breaks Anthropic extended thinking mid-turn
- https://github.com/langchain-ai/langchain/issues/34794 · OPEN · 2026-01-17
- **Chain:** `create_agent` + `SummarizationMiddleware` → `ChatAnthropic` with `thinking` enabled.
- **Trigger / history:** summarization fires *inside* an active tool-use sequence and removes thinking blocks from earlier steps of the same assistant turn.
- **Symptom:** 4xx rejection (`Expected `thinking` or `redacted_thinking`…`). **[observed live by reporter; maintainer could not reproduce]**
- **Root cause / blame:** summarizer's unit of deletion is a message; the provider's unit of validity is a whole assistant turn. Unresolved design conflict.
- **Quote (maintainer):** "We can't categorically preserve all messages in a turn as this would effectively disable summarization on long tasks."
- **Check:** provider-specific invariant "no compaction boundary inside an open tool-use turn when thinking is on".

### 8. `anthropics/claude-code#108706` — Resume after compaction inserts an empty system message inside kept turns, invalidating their thinking
- https://github.com/anthropics/claude-code/issues/108706 · OPEN · 2026-11-10
- **Chain:** Claude Code `--resume` → request assembly → Anthropic Messages API (compaction beta).
- **Trigger / history:** resuming a transcript that begins with a `compaction` block followed by kept turns; the client inserts `{"role": "system", "content": [], "output_config": {"effort": "high"}}` after the first user message, which here is inside the kept span.
- **Symptom:** SILENT corruption by default (kept thinking dropped); 4xx when the strict flag is set. **[observed live with wire capture]**
- **Root cause / blame:** a per-turn setting is carried as a positional message; position is computed relative to "first user message", which compaction changed. Client-side.
- **Quote:** "with `drop_block` (what Claude Code sends) the kept thinking is dropped silently."
- **Check:** differential: straight continuation vs resume of the same transcript must serialize the same kept span.

---

## B. History shape broken by serialization, ordering, injection

### 9. `openai/openai-agents-python#4727` — Streamed tool-call turns from Chat Completions providers poison the session
- https://github.com/openai/openai-agents-python/issues/4727 · CLOSED (fixed, PR #4728 merged) · 2026-08-28. Follow-up `#5342` (two messages in one tool turn) closed NOT_PLANNED after nobody could show a first-party path that produces that history.
- **Chain:** Agents SDK → `OpenAIChatCompletionsModel`/LiteLLM streaming → provider that streams tool-call deltas before same-turn text → Session replay.
- **Trigger / history:** stream order preserved as `[function_call, message]`; on replay the converter emits `assistant{tool_calls}`, `assistant "text"`, `tool`.
- **Symptom:** 4xx rejection on every later turn; poisoned session, including already-persisted sessions.
- **Root cause / blame:** stream handler and non-stream path order outputs differently; the converter only folds one order. Framework.
- **Quote:** "Same model, same turn: non-streamed works, streamed poisons the session — including histories already persisted to Sessions, which fail on every replay."
- **Check:** differential test: one scripted model turn through stream and non-stream paths must persist the same history.

### 10. `openai/codex#44604` — Next sampling request is sent before the last tool output of a batch is appended
- https://github.com/openai/codex/issues/44604 · OPEN · 2026-09-10
- **Chain:** Codex app-server → Responses wire API → third-party strict provider (DeepSeek via gateway in a confirming comment).
- **Trigger / history:** one assistant message batches several tool calls; results land ~70 ms apart and the follow-up request goes out in the gap: a `function_call` with no `function_call_output`.
- **Symptom:** 4xx rejection; poisoned thread ("every later user turn — and every fork of it — fails"). **[observed live, rollout timestamps]**
- **Root cause / blame:** race between tool-result append and next-request assembly. Client.
- **Quote:** "The follow-up sampling request goes out before the *last* tool result of that batch has been appended to the input"
- **Check:** send-boundary pairing validator; schedule fuzzing of tool completion order/latency.

### 11. `openai/codex#52834` — `<image_resize_notice>` is written between tool outputs of the same batch
- https://github.com/openai/codex/issues/52834 · OPEN · 2026-10-10
- **Chain:** Codex desktop → `wire_api="responses"` → self-hosted relay that validates tool pairing strictly.
- **Trigger / history:** two parallel tool calls; the client appends image tool output, then a developer notice message, then the second tool output.
- **Symptom:** 4xx rejection; poisoned thread; recurred 40 minutes after a manual repair. **[observed live, independently reproduced on another setup]**
- **Root cause / blame:** a runtime-injected side message is appended at the point it is generated rather than after the tool batch closes. Client. Tolerated by the first-party backend, rejected by strict relays.
- **Quote:** "the client appended the image tool output, then a **developer `<image_resize_notice>` message**, then the second tool output"
- **Check:** invariant "nothing but tool outputs between an assistant tool_calls message and its last output".

### 12. `openai/codex#42088` — function_call_output can be emitted without call_id and fails strict upstreams
- https://github.com/openai/codex/issues/42088 · OPEN · 2026-09-01 (the bot lists four duplicates; search shows more for automations, goal mode and cross-thread messages `[title only]`)
- **Chain:** Codex desktop (automations / cross-thread injection) → Responses-compatible strict server (DeepSeek, proxies).
- **Trigger / history:** resuming or messaging a thread whose replayed input holds a `function_call_output` item without `call_id`; a commenter ties it to automations, and `#46193` describes these as outputs injected by the runtime with no matching call.
- **Symptom:** 4xx rejection of the whole request; poisoned thread. **[observed live]**
- **Root cause / blame:** injected items are modelled as tool outputs but are not responses to any call. Companion analysis `#46193` (read) shows pairing is enforced only in `normalize_history()` and not when a request is built.
- **Quote:** "Strict deserializers (e.g. DeepSeek) reject the **entire request** at the wire layer, so a single dangling item breaks every message in the thread."
- **Check:** schema + pairing validation at the single send function, not at history rebuild.

### 13. `All-Hands-AI/OpenHands#14287` — RecallAction after a user message produces two consecutive USER turns
- https://github.com/All-Hands-AI/OpenHands/issues/14287 · CLOSED NOT_PLANNED (stale bot) · 2026-05-04
- **Chain:** OpenHands `AgentController` → LiteLLM → SGLang / vLLM with Mistral chat template.
- **Trigger / history:** the runtime's knowledge-recall step is recorded with `EventSource.USER` right after the real user message: `user, user`.
- **Symptom:** 4xx rejection on the first prompt of every session; agent loop stalls. **[observed live]**
- **Root cause / blame:** internal runtime event mapped to the `user` role; strict-alternation templates reject it. The only replies in the thread are from the stale bot.
- **Quote:** "Conversation roles must alternate user/assistant/user/assistant/..."
- **Check:** role-alternation invariant per backend template; run the smoke test against a Mistral-template server.

### 14. `crewAIInc/crewAI#4798` — Claude 4.6 models fail: consecutive assistant messages treated as prefill
- https://github.com/crewAIInc/crewAI/issues/4798 · CLOSED NOT_PLANNED (stale bot) · 2026-03-10
- **Chain:** CrewAI `CrewAgentExecutor` ReAct loop → LiteLLM → Anthropic.
- **Trigger / history:** every loop iteration (response, tool observation, next iteration) is appended as `role:"assistant"`, so the request ends in assistant messages. A commenter narrows it to the ReAct path; the native-tools path is fine.
- **Symptom:** 4xx rejection at the second LLM call after a model upgrade.
- **Root cause / blame:** history shape that older models tolerated; a newer model generation rejects trailing assistant turns. Framework shape + provider contract change.
- **Quote:** "Earlier Claude models (3.5, 4.5) tolerated this, but 4.6 is strict."
- **Check:** "last role" invariant per model generation; rerun the conformance suite on every model-catalog update.

### 15. `langchain-ai/langgraph#6578` — `Command(goto="__end__")` from a tool does not stop the loop, causes invalid message order
- https://github.com/langchain-ai/langgraph/issues/6578 · CLOSED (as expected behaviour) · 2025-12-12
- **Chain:** `create_agent` → tool returns `Command(goto=END, update=[ToolMessage, AIMessage])` → OpenAI-compatible client → Mistral-style endpoint.
- **Trigger / history:** the tool's update appends an `AIMessage`; static edges still route back to the model node, so the request ends with an assistant message.
- **Symptom:** 4xx rejection (`invalid_request_message_order`, code 3230). **[observed live]**
- **Root cause / blame:** graph control-flow semantics (dynamic edge is additive) silently produce a history the backend forbids. Maintainer: expected; use `return_direct=True`.
- **Quote:** "Expected last role User or Tool (or Assistant with prefix True) for serving but got assistant"
- **Check:** last-role invariant before every model node invocation.

### 16. `sst/opencode#65448` — MAX_STEPS_PROMPT assistant prefill: 400 on Gemini 3.5+, silent empty completion on Gemini 3.1
- https://github.com/sst/opencode/issues/65448 · CLOSED NOT_PLANNED (v1 line; fixed in v2 via #45359) · 2026-11-21
- **Chain:** opencode v1 agent/sub-agent with a `steps` limit → Google provider.
- **Trigger / history:** on the last allowed step the runtime appends an *assistant* message carrying the "max steps" prompt and sets `toolChoice: "none"`. With `steps: 1` this happens on every sub-agent spawn.
- **Symptom:** 4xx rejection on newer models; SILENT stop on the older one (`in=8193 out=0 finish=stop`, sub-agent "completed without a text response").
- **Root cause / blame:** assistant prefill used as a control channel. The same malformed request is an error on one model and a silent empty success on another.
- **Quote:** "3.1 predates the no-trailing-model-turn rule, so there is no error to log; the failure is silent and looks like a flaky model."
- **Check:** last-role invariant; treat zero-output `finish=stop` as an error for sub-agent results.

### 17. `sst/opencode#60292` — recovery after a reasoning-only turn that stops with `length` replays an empty assistant message
- https://github.com/sst/opencode/issues/60292 · OPEN (PR #61439 open; reproduced by maintainer bot) · 2026-10-29
- **Chain:** opencode 2.x output-limit recovery → OpenAI-compatible provider that rejects empty assistant content (Moonshot Kimi).
- **Trigger / history:** a reasoning model spends its whole output budget thinking (`finish_reason: "length"`); the runtime continues with a "you hit the output limit" user message, and the truncated turn is replayed as `assistant, content: ""`.
- **Symptom:** 4xx rejection, run exits 1. New in 2.x; 1.18.32 sent no follow-up.
- **Root cause / blame:** a recovery feature for one failure (truncation) manufactures a second one (empty assistant). Framework.
- **Quote:** "The request that carries it contains the truncated turn as an assistant message with `content: \"\"` (the thinking is in `reasoning_content`)."
- **Check:** inject `finish_reason=length` with reasoning-only output; assert the next request has no empty assistant message.

### 18. `huggingface/smolagents#3015` — ToolCallingAgent drops a rejected tool call from memory
- https://github.com/huggingface/smolagents/issues/3015 · OPEN · 2026-10-18
- **Chain:** smolagents `ToolCallingAgent` memory → next-step prompt → any model.
- **Trigger / history:** a native tool call fails validation or the tool raises; `memory_step.tool_calls` is assigned only after all calls return, so the step is stored without the call. Next prompt: empty assistant message followed by an error.
- **Symptom:** SILENT corruption; quality degradation; possible repeated side effects (model cannot see what it did); 4xx on backends that reject empty assistant turns. **[offline probe]**
- **Root cause / blame:** memory write is conditional on success. Framework.
- **Quote:** "On the next step the model receives an empty assistant message followed by the error. It never sees which call it made or with which arguments."
- **Check:** fault-inject a failing tool; assert the next request contains the call and a result for it.

### 19. `agno-agi/agno#7341` — TeamSession.get_messages(member_ids=...) returns duplicate messages
- https://github.com/agno-agi/agno/issues/7341 · CLOSED (fixed, PR #7372 merged) · 2026-04-04
- **Chain:** Agno Team (coordinate mode) → member agent with `add_history_to_context=True` → OpenAI Responses API.
- **Trigger / history:** the member's run is stored twice (standalone run, and inside the team run's `member_responses`); on the *second* delegation the member's history contains every item twice, with identical `fc_…` ids.
- **Symptom:** 4xx rejection on delegation turn 2. **[observed live]**
- **Root cause / blame:** delegation bookkeeping stores one run in two places; history retrieval does not deduplicate by `run_id`. Framework.
- **Quote:** "'Duplicate item found with id fc_0c9822d1457b94430069d19812186c8194b15a6c3d646984fc. Remove duplicate items from your input and try again.'"
- **Check:** unique-id invariant over the request; a two-delegation regression test.

---

## C. Interrupts, cancellation, limits, and failed delegations leaving dangling calls

### 20. `langchain-ai/langgraph#6726` — handle_tool_errors=True does not catch asyncio.CancelledError
- https://github.com/langchain-ai/langgraph/issues/6726 · OPEN · 2026-01-28 (three PRs open)
- **Chain:** LangGraph `ToolNode` → checkpointed state → next model call.
- **Trigger / history:** tool task is cancelled mid-execution; `except Exception` misses `CancelledError` (a `BaseException`), so no error `ToolMessage` is written: `AIMessage(tool_calls)` with no result.
- **Symptom:** framework raises `INVALID_CHAT_HISTORY` on resume (or provider 4xx).
- **Root cause / blame:** error-to-message conversion covers `Exception` only. Disputed: one reply says the user should not cancel that way.
- **Quote:** "Instead of cancelling the task with `task.cancel()`, I suggest you raise an appropriate `Exception`."
- **Check:** inject cancellation at each await between tool call and result; validate persisted history.

### 21. `google/adk-python#3971` — Persistent crash loop caused by missing tool_result after interrupted execution
- https://github.com/google/adk-python/issues/3971 · CLOSED COMPLETED · 2025-12-18 (linked PRs #4055/#4056 closed; final fix not seen in the part read)
- **Chain:** ADK session service → `LiteLlm` → Anthropic / OpenAI.
- **Trigger / history:** server restart, OOM, deploy, or browser refresh during tool execution; the `tool_use` event is persisted, the result never is.
- **Symptom:** 4xx rejection on every resume; poisoned session. **[observed live via LiteLLM repro]**
- **Root cause / blame:** no validation or healing of event history before send (confirmed by a collaborator). Framework.
- **Quote:** "rendering the session permanently unrecoverable (\"bricked\") without manual database intervention."
- **Check:** kill the process between call and result persistence; resume; assert the request is well-formed.

### 22. `openai/openai-agents-python#5642` — conversation_id run stopping at max_turns leaves tool calls without outputs
- https://github.com/openai/openai-agents-python/issues/5642 · OPEN · 2026-11-09
- **Chain:** Agents SDK → Responses + Conversations API (server-managed history).
- **Trigger / history:** run hits `max_turns` right after a tool turn; tools have executed but outputs are never delivered; the *server-side* conversation keeps the `function_call` items.
- **Symptom:** 4xx on every later turn (`No tool output found for function call`); also occurs when a `max_turns` error handler makes the run look successful. **[offline probe; maintainer confirms outputs stay local, live 400 unverified]**
- **Root cause / blame:** both max_turns exits skip delivering pending outputs; an earlier fix (#4160) covered client sessions only. With server-managed state the client cannot repair history by rewriting it.
- **Quote (maintainer):** "The open question is what the hosted API does on the next turn. The current test defines the 400 in its mock"
- **Check:** force every loop-exit path (max_turns, handler, exception) after a tool turn; assert no unanswered call remains in whichever store holds history.

### 23. `openai/openai-agents-python#6091` — Session drops in-flight and completed sibling function_calls on cancellation
- https://github.com/openai/openai-agents-python/issues/6091 · OPEN · 2026-11-19
- **Chain:** Agents SDK `Runner.run`/`run_streamed` + `Session` → next turn's model input.
- **Trigger / history:** cancel or timeout while one tool of a parallel batch is in flight; the session keeps only the user message. Completed sibling calls *and their side effects* vanish from history; the next turn is `[user(turn1), user(turn2)]`.
- **Symptom:** SILENT corruption; duplicate external side effects likely. No error anywhere. **[offline probe with side-effect ledger]**
- **Root cause / blame:** outer `CancelledError` re-raises before `save_result_to_session`. A commenter shows that persisting the call alone does not help, because `drop_orphan_function_calls` strips unanswered calls before send: the well-formedness repair itself erases the evidence.
- **Quote:** "the model receives only `[user(turn1), user(turn2)]` with zero visibility that those tool calls were already started or completed"
- **Check:** side-effect ledger vs history: every executed tool must appear in the next request (call + real or "outcome unknown" output).

### 24. `google/adk-python#8241` — A task sub-agent that raises ends the parent's turn; the saved delegation is re-dispatched forever
- https://github.com/google/adk-python/issues/8241 · OPEN (PR #8245 open; reproduced by a collaborator on 2.0.0-2.14.1) · 2026-11-18
- **Chain:** ADK chat-mode parent → task-mode sub-agent (workflow engine) → session history.
- **Trigger / history:** the sub-agent's model call raises; the parent's delegation function call is already saved with no response; `_find_unresolved_task_delegations` re-dispatches it on every later user message.
- **Symptom:** hang/infinite loop at session granularity: every message fails the same way, even unrelated ones. **[offline probe]**
- **Root cause / blame:** delegation goes through a different execution path than tools, so tool-error callbacks that would synthesize a function response never run. Framework.
- **Quote:** "every later message of the session dispatches it again, fails again, and ends the turn again."
- **Check:** fault-inject sub-agent failure; assert a function response exists and the next user message reaches the root model.

### 25. `sst/opencode#57373` — Tool parts with state.status "error" still produce orphaned tool_use
- https://github.com/sst/opencode/issues/57373 · CLOSED NOT_PLANNED (v1 core bundled in a downstream app; v2 adds a placeholder result) · 2026-10-20
- **Chain:** opencode core (v1) sub-agent ("Agent") tool call → provider 5xx → history builder → Anthropic-format endpoint (via shim).
- **Trigger / history:** a sub-agent tool call completes round-trip but the provider returns 5xx; the part is stored with `status:"error"`; the builder emits the `tool_use` and no `tool_result`.
- **Symptom:** 4xx rejection, `retryable=false`, poisoned session. **[observed live, from session DB]**
- **Root cause / blame:** an earlier fix covered *interrupted* calls only; *errored* calls are a different state. Framework.
- **Quote:** "the entry point is different: the call is not interrupted. It completes round-trip, the provider returns a 5xx, and the part is persisted in `error` state."
- **Check:** enumerate tool-part states × history builder; each state must serialize to a paired call/result.

### 26. `langchain-ai/langgraph#5277` — Agent handoff with parallel calls error with openai
- https://github.com/langchain-ai/langgraph/issues/5277 · CLOSED (docs change) · 2025-06-30
- **Chain:** LangGraph multi-agent how-to (handoff tools) → `ToolNode` parallel execution → OpenAI gpt-4o.
- **Trigger / history:** the model returns `[book_flight, handoff]` in one message; `ToolNode` runs both in parallel; the handoff tool copies `state["messages"]` plus only its own `ToolMessage` to the next agent, whose first model call sees an assistant message with two tool calls and one result.
- **Symptom:** 4xx rejection (reporter's diagnosis; error text not in the part read). Works with parallel tool calls disabled.
- **Root cause / blame:** a handoff is a control transfer disguised as a tool call; batching it with ordinary tools makes the transferred history a mid-batch snapshot. Resolved by documentation.
- **Quote (maintainer):** "you're correct parallel tool calling should be disabled since it easy to get into an ill defined state."
- **Check:** scripted model that emits handoff + sibling tool in one message; validate the callee's first request.

---

## D. Sub-agents, handoffs, and model switches (history crossing a model boundary)

### 27. `openai/openai-agents-python#2503` — handoff with nest_handoff_history=True can send orphan reasoning item
- https://github.com/openai/openai-agents-python/issues/2503 · CLOSED (fixed, PR #2508 merged) · 2026-02-17
- **Chain:** Agents SDK handoff (history nesting) → Responses API, `gpt-5-mini` both sides.
- **Trigger / history:** on handoff the prior transcript is flattened into one assistant summary message, but a raw `{"id":"rs_…","type":"reasoning"}` item survives next to it with nothing following it.
- **Symptom:** 4xx rejection at the callee's first call. **[observed live]**
- **Root cause / blame:** nesting filter removed role-bearing items only; reasoning items have a `type`, not a `role`. Same class as `#2171` (read: tool calls duplicated next to the summary for the same reason).
- **Quote:** "Item '...reasoning...' of type 'reasoning' was provided without its required following item."
- **Check:** after any history transform, validate item adjacency rules for the target API.

### 28. `openai/openai-agents-python#569` — Reasoning model items provided to general model
- https://github.com/openai/openai-agents-python/issues/569 · CLOSED COMPLETED · 2025-04-22
- **Chain:** Agent A (o4-mini) → `to_input_list()` → Agent B (gpt-4.1), Responses API.
- **Trigger / history:** A's output history, including reasoning items, is passed as B's input.
- **Symptom:** 4xx rejection. **[observed live]**
- **Root cause / blame:** history items are model-class-specific; nothing strips them at the boundary. Maintainer response: add a strip utility, a handoff filter, and an input-preparation hook, i.e. caller-side filtering.
- **Quote:** "Reasoning input items can only be provided to a reasoning or computer use model. Remove reasoning items from your input and try again."
- **Check:** cross-model replay matrix: history produced by model X replayed to model Y for each configured pair.

### 29. `openai/openai-agents-python#1605` — Tool results as model input fail with harmony-backed models (gpt-oss)
- https://github.com/openai/openai-agents-python/issues/1605 · CLOSED COMPLETED · 2025-08-28
- **Chain:** Agent 1 (qwen3-32b on vLLM, with tools) → `to_input_list()` → Agent 2 (gpt-oss on vLLM 0.10.1.1, chat-completions route, harmony encoding).
- **Trigger / history:** the second agent has no tools but receives the first agent's tool call and tool result. The converter emits `role:"tool"` without `name`; harmony requires one.
- **Symptom:** 4xx rejection from vLLM preprocessing. **[observed live, with server traceback]**
- **Root cause / blame:** OpenAI's chat schema does not require `name` on tool messages; the harmony template does. Blame was split between SDK converter, vLLM, and usage.
- **Quote:** "'Tools should have a name! None'"
- **Check:** replay the same tool-bearing history against N backend templates.

### 30. `openai/codex#33551` — Multi-Agent V2 sends OpenAI-specific agent_message items to external Responses providers
- https://github.com/openai/codex/issues/33551 · OPEN · 2026-07-16
- **Chain:** Codex parent (OpenAI model) → Multi-Agent V2 spawn → child configured with an external Responses provider (Ollama, others).
- **Trigger / history:** the child's task arrives as a Responses item of type `agent_message` (optionally with `encrypted_content`). The multi-agent protocol version is fixed by the root task's first parent model and inherited by the whole tree; switching models later does not change it.
- **Symptom:** 4xx/422 at the child's first request; delegation impossible. **[observed live, request capture; several confirmations]**
- **Root cause / blame:** inter-agent messages use a vendor-private item type and encryption extension. Client design; `#17598` (read) is the earlier, broader report.
- **Quote:** "Even when that captured request had no encrypted payload, Ollama Responses still could not process the non-standard item type."
- **Check:** for each provider in config, validate every outgoing item type against that provider's declared capability set before spawn.

### 31. `openai/codex#34833` — MultiAgentV2 cross-provider subagent cannot consume encrypted task assignment
- https://github.com/openai/codex/issues/34833 · OPEN · 2026-07-22
- **Chain:** Codex parent (OpenAI) → Multi-Agent V2 → child on a non-OpenAI Chat Completions provider (Kimi).
- **Trigger / history:** the assignment travels only in an encrypted field; child metadata (role, provider, model) is all correct.
- **Symptom:** SILENT failure: no error at spawn, the child runs and reports it has no task. A related path ends with `Encrypted function output content could not be decrypted or decoded.`
- **Root cause / blame:** opaque provider-bound payload crossing a provider boundary; nothing rejects the unsupported combination up front.
- **Quote:** "the child sees an empty visible `Payload:` and reports that it has no assignment."
- **Check:** end-to-end canary per parent/child provider pair (child must echo a marker from its assignment).

### 32. `agno-agi/agno#5713` — Cross-provider session incompatibility: Gemini tool messages fail when replayed through OpenAI
- https://github.com/agno-agi/agno/issues/5713 · CLOSED · 2025-12-13
- **Chain:** Agno agent + persisted session (Firestore) → Gemini, then OpenAI on the same session.
- **Trigger / history:** user switches model mid-session; stored tool messages are in the first provider's shape (`content` as a list containing a string, call id nested under `tool_calls`).
- **Symptom:** 4xx rejection (`Missing parameter 'tool_call_id'…`). **[observed live]**
- **Root cause / blame:** the session store persists provider-specific message shapes instead of a normalized form. Maintainers call it a known limitation.
- **Quote (maintainer):** "This is a known limitation when switching the model inside the same session."
- **Check:** cross-provider replay matrix on a stored session containing tool calls.

### 33. `agno-agi/agno#10887` — Claude returns 400 when history contains tool call IDs outside `^[a-zA-Z0-9_-]+$`
- https://github.com/agno-agi/agno/issues/10887 · OPEN (fix PRs auto-closed by contributor policy) · 2026-10-08
- **Chain:** Agno session started on an OpenAI-compatible host whose tool ids look like `query:2` → continued on Anthropic.
- **Trigger / history:** model switch; ids generated by backend A are replayed verbatim to backend B.
- **Symptom:** 4xx rejection, non-retryable, including `count_tokens`. Reporter says found in production.
- **Root cause / blame:** an id-reformatting helper exists and is called for three other formatters, but not for Claude. Framework.
- **Quote:** "Some OpenAI-compatible hosts return IDs like `query:2`"
- **Check:** per-backend id-format invariant at send; fuzz tool-call ids from the union of observed formats.

### 34. `RooCodeInc/Roo-Code#11785` — Condensing with a different model breaks continuation; dedicated condensing model removed
- https://github.com/RooCodeInc/Roo-Code/issues/11785 · OPEN · 2026-02-27. Related `#11716` (read): a fallback thought-signature string, injected when signatures are missing after condensing or a cross-model switch, works on the direct Gemini API but is rejected by Vertex AI.
- **Chain:** Roo Code task on Claude Opus → manual switch to Gemini Flash for condensing → switch back.
- **Trigger / history:** user condenses with a cheap model, then resumes with the original model.
- **Symptom:** 4xx ("only API errors") after switching back; cost blow-up if the user avoids the switch.
- **Root cause / blame:** the project *deliberately removed* the cheap-model-for-compaction feature because histories are not portable. Design retreat rather than fix.
- **Quote (commit message cited in thread):** "Modern conversations include provider-specific data (tool calls, reasoning blocks, thought signatures) that only the originating model can properly understand and summarize."
- **Check:** compaction-model × main-model replay matrix.

### 35. `cline/cline#14965` — "reasoning_content … must be passed back": Cline replays tool_use-only assistant turns with no reasoning block
- https://github.com/cline/cline/issues/14965 · OPEN (PR #14987 open) · 2026-10-09. Same error class read in `RooCodeInc/Roo-Code#12196` (reasoning nested inside `content` as `type:"reasoning"`) and `sst/opencode#60038` (third-party client via a gateway; closed as client-side).
- **Chain:** Cline desktop → gateway → DeepSeek thinking-mode model; session started on a different provider id for the same model family.
- **Trigger / history:** long tool-heavy session; a minority of assistant turns are persisted without a thinking block and replayed as-is.
- **Symptom:** 4xx on every subsequent send; poisoned session. **[observed live, transcript statistics]**
- **Root cause / blame:** the backend requires each replayed assistant turn to carry its reasoning; the client persists reasoning only when present in a particular shape. Each side blames the other across the three issues.
- **Quote:** "41 of 209 assistant turns are `tool_use`-only with no `thinking` block"
- **Check:** invariant "every assistant turn replayed to a thinking-mode backend carries reasoning"; long-run soak with transcript linting.

### 36. `sst/opencode#64352` — Injected subagent-completion prompt switches session model to the subagent's model
- https://github.com/sst/opencode/issues/64352 · OPEN · 2026-11-17 (reported as regression of #46111 / #42893; maintainer bot could not reproduce and suspects the desktop client)
- **Chain:** opencode parent on hosted model A → background sub-agent on local LM Studio model B → completion injected into parent during auto-compaction.
- **Trigger / history:** the sub-agent result is injected as a prompt with no `agent`/`model` fields at the same second auto-compaction starts; the parent's next turn runs on B.
- **Symptom:** SILENT model switch; the stray generation on B is never cancelled; cost and quality impact.
- **Root cause / blame:** model selection is implicit per-prompt state; an injected prompt inherits the wrong default. Not confirmed by maintainers.
- **Quote:** "its result is injected into the parent session as a prompt with no `agent`/`model` fields."
- **Check:** invariant "model of turn N+1 == session's pinned model unless a user action intervened", asserted across sub-agent completion × compaction interleavings.

### 37. `anthropics/claude-code#98516` — Bedrock: subagent model alias resolved with the parent session's inference-profile prefix
- https://github.com/anthropics/claude-code/issues/98516 · OPEN (marked duplicate later) · 2026-09-30
- **Chain:** Claude Code parent on Bedrock `us.` profile → sub-agent with `model: sonnet` → Bedrock.
- **Trigger / history:** sub-agent spawn resolves the alias using the parent's regional prefix instead of the configured `ANTHROPIC_DEFAULT_SONNET_MODEL` (a `global.` profile).
- **Symptom:** 4xx `model_not_found` at every such sub-agent's first call; top-level sessions with the same alias work. **[observed live; still reproducing on a later version per comment]**
- **Root cause / blame:** child configuration derived from parent runtime state rather than from config. Client.
- **Quote:** "API Error (us.anthropic.claude-sonnet-5-5): 400 The provided model identifier is invalid.."
- **Check:** spawn each alias as a sub-agent under each parent profile; compare the resolved model id with the top-level resolution.

---

## E. Error propagation, retries, truncation

### 38. `openai/codex#48870` — HTTP 400 context_length_exceeded maps to InvalidRequest, so local-provider auto-compaction cannot recover
- https://github.com/openai/codex/issues/48870 · OPEN · 2026-09-28
- **Chain:** Codex app-server → built-in `ollama` provider (Responses wire) → local OpenAI-compatible server.
- **Trigger / history:** long thread exceeds the server's context; local servers reject *synchronously with HTTP 400 before any SSE stream*, while Codex recognises overflow only inside a streamed `response.failed` event.
- **Symptom:** hang/retry loop then failed turn; auto-compaction never reaches its "drop oldest and retry" arm.
- **Root cause / blame:** overflow classified by transport position, not by content. Client; two local servers shown with two different wordings.
- **Quote:** "It resends the identical oversized request until the retry budget runs out"
- **Check:** inject overflow in each backend's dialect and transport (HTTP 400 vs in-stream); assert the next request is smaller.

### 39. `sst/opencode#56296` — long sessions stuck at provider input limit; auto-compaction never triggers
- https://github.com/sst/opencode/issues/56296 · CLOSED (fixed, PR #57982 merged; reproduced by maintainer bot) · 2026-10-17
- **Chain:** opencode 2.x → gateway → DeepSeek model.
- **Trigger / history:** the model catalog advertises a 1M context; the gateway enforces ~270k. Proactive compaction never fires, and the gateway's rejection text is not in the overflow classifier, so reactive compaction never fires either.
- **Symptom:** 4xx on every request including trivial ones; poisoned session. Manual compaction works.
- **Root cause / blame:** two independent disagreements with the server: advertised limit and error wording.
- **Quote:** "automatic compaction never runs before the gateway's actual input limit (~just above 270k) is reached."
- **Check:** mock server with a lower real limit than advertised and an unknown error string; assert recovery.

### 40. `crewAIInc/crewAI#8488` — Context compaction dies on first provider rejection; chars/4 estimate
- https://github.com/crewAIInc/crewAI/issues/8488 · OPEN (PR #8489 open) · 2026-10-24
- **Chain:** CrewAI `handle_context_length` → summarizer LLM (models without a native tokenizer).
- **Trigger / history:** overflow recovery chunks the history for summarization using a chars/4 estimate; token-dense content (code) overflows the summarizer too. A refactor removed the retry ladder (4.0 → 3.0 → 2.5 chars/token).
- **Symptom:** crash of the whole run during recovery. **[offline probe, A/B against the pre-refactor commit]**
- **Root cause / blame:** client-side token estimate disagrees with the server tokenizer; the recovery path has no second attempt. Related read: `#8316` (recovery summarizes successfully, then stops without resuming the task) and `#4381` (Anthropic overflow wording absent from the pattern list).
- **Quote:** "pre-packs chunks purely by `get_input_tokens_count` — which is a **chars/4 estimate** for models without a native tokenizer"
- **Check:** recovery test with a tokenizer at 2 chars/token; assert the run survives.

### 41. `langchain-ai/langchain#41155` — SummarizationMiddleware: with_retry() re-sends the identical request after ContextOverflowError
- https://github.com/langchain-ai/langchain/issues/41155 · CLOSED (fixed, PR #41159 merged) · 2026-10-08
- **Chain:** `SummarizationMiddleware` → summary model wrapped in `with_retry()`.
- **Trigger / history:** the summary call itself overflows; default retry policy retries every `Exception` three times with backoff.
- **Symptom:** latency and wasted calls; the error is only delayed.
- **Root cause / blame:** generic retry wrapper around a deterministic failure. Framework.
- **Quote:** "An overflow is deterministic for a given input: the second and third attempts send the identical prompt and cannot succeed, they only delay the error."
- **Check:** invariant "no byte-identical resend after a deterministic 4xx".

### 42. `langchain-ai/langchain#41323` — SummarizationMiddleware deletes conversation history when the summary model returns an empty reply
- https://github.com/langchain-ai/langchain/issues/41323 · OPEN · 2026-10-20. Sibling read: `google/adk-python#8127` (compaction accepts a `MAX_TOKENS`-truncated or `SAFETY`-blocked summary and replaces history with it; OPEN, PR #8128).
- **Chain:** agent → summarization model (often a cheaper one) → state rewrite (`RemoveMessage` + summary).
- **Trigger / history:** the summary call *succeeds* with empty text; the middleware removes the old messages and installs the empty summary.
- **Symptom:** SILENT corruption: history is gone, no error. **[offline probe]**
- **Root cause / blame:** an earlier fix (#39268) handled the summary call *raising*; success-with-garbage follows the happy path. Framework.
- **Quote:** "a call that **succeeds with empty text** still goes through the same path."
- **Check:** inject empty / truncated / refusal summaries; assert original history is retained.

### 43. `openai/openai-agents-python#4885` — AnyLLM and LiteLLM return successful empty output for truncated responses
- https://github.com/openai/openai-agents-python/issues/4885 · CLOSED (not accepted as filed) · 2026-09-06
- **Chain:** Agents SDK → `LitellmModel` / `AnyLLMModel` → OpenAI-compatible provider (later reproduced on Ollama with `max_tokens=1`).
- **Trigger / history:** provider returns `finish_reason="length"`, `content=null`, no tool calls; adapters return `ModelResponse(output=[])`, and the Runner returns `final_output=""`.
- **Symptom:** SILENT stop: the run "succeeds" with an empty answer. The built-in `OpenAIChatCompletionsModel` raises for the same response.
- **Root cause / blame:** three adapters for the same wire format disagree on truncation. Disputed: maintainer declined without real-world evidence; a commenter then supplied a real Ollama reproduction.
- **Quote (maintainer):** "Without confirming real-world impact, we won't move forward with this possibly breaking change to existing use cases."
- **Check:** inject `finish_reason=length` with empty content through every adapter; outcomes must agree.

### 44. `langchain-ai/langchain#41285` — truncated tool-call arguments are parsed leniently after the stream ends
- https://github.com/langchain-ai/langchain/issues/41285 · OPEN · 2026-10-17
- **Chain:** any streaming chat model → `generate_from_stream` → agent tool executor.
- **Trigger / history:** stream ends mid-arguments (`'{"operation": "replace", "blocks": [{"type": "hea'`); partial-JSON parsing, meant for live display, is applied to the *final* message and yields `{'operation': 'replace', 'blocks': [{'type': 'hea'}]}` in `tool_calls`, with `invalid_tool_calls` empty.
- **Symptom:** SILENT corruption: the tool executes with half its input.
- **Root cause / blame:** streaming-UX leniency leaks into final aggregation. Framework.
- **Quote:** "No error or stack trace. The bug is silent: a tool call whose arguments were cut off by the end of the stream comes out as a valid-looking tool call."
- **Check:** truncate tool-call argument streams at every byte offset; assert the result is `invalid_tool_calls`, never an executable call.

### 45. `cline/cline#15323` — Stream retry keeps the failed attempt's text
- https://github.com/cline/cline/issues/15323 · OPEN · 2026-10-24
- **Chain:** Cline CLI `AgentRuntime` → AI SDK stream retry → provider (Anthropic `overloaded_error` mid-stream as the example).
- **Trigger / history:** attempt 1 streams some text then errors; the automatic retry returns a tool call. The saved assistant message is attempt-1 text + attempt-2 tool call, replayed in every later request.
- **Symptom:** SILENT corruption of history (a message the model never produced); duplicated text if the retry also emits text.
- **Root cause / blame:** the retry layer buffers only tool parts; text deltas already left the stream and cannot be retracted. Also retries without checking error type. Framework.
- **Quote:** "The model never produced that message."
- **Check:** inject a mid-stream error after N text deltas; assert the persisted message equals exactly one attempt's output.

### 46. `openai/codex#62809` — Custom provider named "OpenAI" defaults to remote compaction v2; long threads become unusable
- https://github.com/openai/codex/issues/62809 · OPEN · 2026-11-20
- **Chain:** Codex desktop → custom Responses-compatible relay whose *display name* is `OpenAI` → third-party model.
- **Trigger / history:** thread crosses the auto-compact threshold; Codex chooses the vendor-native remote compaction protocol; the upstream returns no `compaction` item.
- **Symptom:** fatal error on every later message; the thread is stuck above threshold because the pre-turn compaction is what fails.
- **Root cause / blame:** provider capability inferred from a mutable display string; compaction failure is `Fatal` with no fallback to local compaction. Reporter's source reading.
- **Quote:** "`ModelProviderInfo::is_openai()` in `codex-rs/model-provider-info/src/lib.rs` is `self.name == \"OpenAI\"`"
- **Check:** compaction conformance test per configured provider; fallback assertion when the compaction response is malformed.

### 47. `continuedev/continue#13254` — Ollama provider drops `tools` after the first tool call
- https://github.com/continuedev/continue/issues/13254 · OPEN (three PRs open) · 2026-09-11
- **Chain:** Continue agent mode → native Ollama provider → local model.
- **Trigger / history:** on the turn right after a tool result, the last message is `tool`, not `user`; the provider attaches the tool schema only when the last message is `user`.
- **Symptom:** SILENT stop of the loop: one tool call per user message, then the model narrates its next step as prose. Reads as "the local model is weak".
- **Root cause / blame:** request builder keyed on last-message role; written for single-turn chat. Framework.
- **Quote:** "`if (options.tools?.length && ollamaMessages.at(-1)?.role === \"user\") {`"
- **Check:** invariant "tool list is identical on every request of one agent run unless the agent changed"; two-step tool-loop test per provider adapter.

---

## F. Context and output accounting disagreements

### 48. `openai/codex#41338` — Inline image output costs ~230 tokens but 4.2 MB on the wire
- https://github.com/openai/codex/issues/41338 · OPEN · 2026-08-28
- **Chain:** Codex app → `view_image` tool outputs inlined as data URLs → Responses backend (websocket, then HTTP fallback).
- **Trigger / history:** eight images accumulate in history; token accounting says 233,226 / 258,400 while the request body is 34.78 MB.
- **Symptom:** pre-turn compaction fails, then `{"detail":"Bad Request"}` on every turn; poisoned thread. A commenter reports the milder variant: compaction succeeds but each turn takes minutes because images are retained.
- **Root cause / blame:** context management is denominated in tokens; the binding limit is bytes. A token-budget compactor evicts text and keeps the images.
- **Quote:** "**1,843 tokens — 0.71% of the 258,400 context window — for 92% of the request body.**"
- **Check:** track serialized request bytes alongside tokens; budget test with large binary tool outputs.

### 49. `anthropics/claude-code#106148` — Session doesn't compact on Vertex AI's 30 MB request-size error
- https://github.com/anthropics/claude-code/issues/106148 · OPEN · 2026-10-30
- **Chain:** Claude Desktop (Cowork/Code) → LLM gateway (LiteLLM) → Vertex AI.
- **Trigger / history:** long session with many tool results, files, and screenshots exceeds a *byte* limit while far below the token window.
- **Symptom:** 4xx (`400 FAILED_PRECONDITION`), then unrecoverable: retries and the summary request both carry the full conversation.
- **Root cause / blame:** overflow recovery is keyed to "prompt is too long"; a byte-size rejection from another backend is not classified as overflow.
- **Quote:** "Retrying sends the same oversized request, and asking for a summary fails too, because that request also carries the full conversation."
- **Check:** inject backend-specific size errors; assert compaction is attempted on a *reduced* payload.

### 50. `RooCodeInc/Roo-Code#12279` — LiteLLM: Requested token count exceeds the model's maximum context length
- https://github.com/RooCodeInc/Roo-Code/issues/12279 · OPEN · 2026-05-06
- **Chain:** Roo Code → LiteLLM proxy → Together AI (DeepSeek model).
- **Trigger / history:** first request of a task; the client requests `max_tokens` equal to the whole context window.
- **Symptom:** 4xx on every request for affected models.
- **Root cause / blame:** per the bot analysis, the model-info fetcher falls back to `max_tokens` (the window) when the proxy omits `max_output_tokens`. The server adds input + requested output; the client treats them as separate budgets.
- **Quote:** "You requested a total of 521014 tokens: 9014 tokens from the input messages and 512000 tokens for the completion."
- **Check:** invariant `input_estimate + max_tokens <= context_window` at send.

---

## Appendix: also opened and read (one line each)

| Issue | State | One-line finding |
|---|---|---|
| `langchain-ai/langchain` PR #33265 | closed unmerged | Fix for #33245; stalled on "bug vs devx". |
| `langchain-ai/langchain#40853` | closed, fixed (#40864) | Invalid-tool-call repair added for OpenAI-style providers emits a `tool_result` with no `tool_use` on Anthropic; 400 after any invalid tool call. |
| `langchain-ai/langchain#42010` | open | `ChatOpenAI` forwards Anthropic server-tool blocks from earlier turns (found by source inspection; mirror issue #41811 for the other direction). |
| `langchain-ai/langchain#41166` | open | `count_tokens_approximately` drops tool-call args when `content` is a list: 1027 vs 6 estimated tokens for the same call, so trimming triggers late. |
| `langchain-ai/langgraph#6302` | closed stale | `SummarizationNode` as `pre_model_hook` intermittently yields "AIMessages with tool_calls that do not have a corresponding ToolMessage"; closed in favour of the new middleware. |
| `langchain-ai/langgraph#4397` | closed not planned | HITL approval flow re-enters an agent and executes the tool again; Bedrock rejects "Too many tool_result blocks found: 3, expected 1". |
| `openai/openai-agents-python#5342` | closed not planned | Residual of #4727; no first-party path generates the history. |
| `openai/openai-agents-python#6007` | open | Compaction session wrapper hides the store's limit, so window-boundary cleanup is skipped and an orphan `function_call_output` is sent. |
| `openai/openai-agents-python#5451` | open | Streamed Chat Completions turns report `response_id="__fake_id__"`; after a handoff to a Responses agent it is sent as `previous_response_id` and to `/responses/compact`. |
| `openai/openai-agents-python#5595` | closed | Nested handoff summary parser restores a `name` key that the Chat Completions converter rejects; maintainer: normal handoffs do not add it. |
| `openai/openai-agents-python#4125` | closed, fixed (#4126) | Output-guardrail trip on a resumed approval turn leaves an orphan `function_call` in `run_streamed` only. |
| `openai/openai-agents-python#3861` | closed | Non-buffered streaming finalizes tool calls with empty name/id, buffered path raises; maintainer asked for a real provider stream. |
| `openai/openai-agents-python#3709` | closed, declined | `response_format` sent on every turn; vLLM's guided decoding then suppresses tool calls and the model hallucinates a schema-shaped answer. Maintainer: vLLM limitation. |
| `openai/openai-agents-python#1790` | closed stale | Handoff fails with gpt-oss-20b on vLLM chat completions, works on Responses; attributed to server-side tool calling. |
| `openai/openai-agents-python#1660` | closed | GPT-5 + hosted tools: "reasoning … provided without its required following item"; maintainer reproduced and escalated server-side. |
| `openai/openai-agents-python#2171` | closed, fixed (#2323) | Nested handoff history filter keys on `role`, so tool call/output items survive next to the summary (duplicate context). |
| `microsoft/autogen#8238` | open | `HandoffMessage.context` splices another agent's messages into the callee's context with their roles intact, including `system`. |
| `microsoft/autogen#6859` | closed not a bug | Shared history across handoffs; on a vLLM-served model the agent calls a transfer tool it saw in history but does not own. |
| `microsoft/autogen#7115` | open, no reply | Upstream agent's output hits `max_tokens` and is split; downstream agent's tool call arrives with `arguments='{}'`. |
| `openai/codex#46193` | open | Location analysis: orphan repair (`ensure_call_outputs_present`) has one call site in history normalization; `build_responses_request` validates nothing. |
| `openai/codex#17598` | open | Sub-agents with custom providers: child keeps parent's provider, or provider is overwritten to `openai` after an update. |
| `openai/codex#7628` | closed dup | SSE parser overwrote tool names with empty strings from later deltas; next turn 400 `tool_calls[0].function.name: empty string`. |
| `openai/codex#5775` | closed | LM Studio provider: context meter stuck at 100%, so auto-compaction never fires; cause not stated in the part read. |
| `sst/opencode#64481` | closed not planned | `response.failed` in a 387k-token session followed by tool calls with `{}` args looping; maintainer bot could not reproduce the persistence claim. |
| `sst/opencode#63449` | closed, no repro | Background compaction (different provider for the compaction model) at a tool-call boundary, then every generation hangs. |
| `sst/opencode#64724` | closed | Output stops when the model emits literal `<|im_end|>` text; direct curl to the server completes. |
| `sst/opencode#60038` | closed dup | DeepSeek `reasoning_content must be passed back`; error persists after switching base URL, showing the client's stored history is the carrier. |
| `google/adk-python#8127` | open (PR #8128) | See record 42. |
| `google/adk-python#7977` | closed, fixed | Gemma-4 workaround emits `role="tool_responses"`; Vertex MaaS OpenAI-compatible endpoint rejects the role. Provider allow-list was missing one entry. |
| `google/adk-python#8109` | open | LiteLLM path drops OpenRouter `reasoning_details` on replay; reporter says it came from reading code, never run live. |
| `crewAIInc/crewAI#8316` | open | See record 40. |
| `crewAIInc/crewAI#4381` | closed stale | See record 40. |
| `agno-agi/agno#9373` | open | Unpaired tool calls from interrupted runs are replayed verbatim by three more formatters; a contributor adds a deterministic trigger (HITL continue with background streaming). |
| `agno-agi/agno#9960` | closed | Without `previous_response_id` chaining, a `function_call` is re-sent without its reasoning item; a later model family is missed by a model-name prefix check. |
| `agno-agi/agno#5844` | closed, fixed (#5848) | Internal HITL flags (`requires_confirmation`, `external_execution`) leak into the tool schema; vLLM returns 400. |
| `huggingface/smolagents#2923` | open | `stop` sequences applied by the provider to reasoning text cut the model off mid-thought; 6 of 19 steps empty on one backend. |
| `huggingface/smolagents#2683` | open | Pending tool calls keyed by provider id; empty or duplicate ids overwrite each other, so only the last executes, silently. |
| `All-Hands-AI/OpenHands#18637` | open | Multi-part result of a delegated task serialized as several `function_call_output` items with one `call_id`; one backend fails mid-stream. |
| `All-Hands-AI/OpenHands#4920` | closed not planned | 2024-11: OpenRouter + gpt-4o-mini: "messages with role 'tool' must be a response to a preceeding message with 'tool_calls'" on a trivial prompt; cause not established in the part read. |
| `cline/cline#9092` | closed stale | Several shell commands in one turn: "number of toolResult blocks … exceeds the number of toolUse blocks of previous turn"; auto-retry replays it three times. |
| `cline/cline#7262` | open | Large writes via an enterprise gateway: repeated "empty or unparsable response"; maintainers say provider-side. |
| `RooCodeInc/Roo-Code#12196` | open | See record 35. |
| `RooCodeInc/Roo-Code#12248` | open | "400: No tool output found for function call" on larger tasks; bot analysis points at the native Responses provider. |
| `RooCodeInc/Roo-Code#11716` | closed | See record 34. |
| `block/goose#13344` | closed invalid | Reporter retracted: goose emits `tool_call_id`; the fault was in their own gateway. Useful as a misattribution example. |
| `block/goose#13638` | open | Malformed tool-call JSON with `finish_reason="tool_calls"` is reported as "hit the output token limit". |
| `block/goose#11318` | closed | LM Studio "Stop at Limit": request fits by 14 tokens, completion ends with `finish_reason: "length"`, no auto-compaction. Maintainer: "arguably correct behavior at every layer". |
| `anthropics/claude-code#8763` | closed | "tool_use ids were found without tool_result blocks immediately after"; users correlate with parallel tool calls and PostToolUse hook output arriving as user messages. Root cause not stated by maintainers in the part read. |
| `anthropics/claude-code#66204` | closed, fixed in 2.1.169 | `/resume` of a session with thinking blocks: "Invalid `signature` in `thinking` block". |

---

## Patterns

Counts are over the 99 items read; an issue can support more than one pattern.

### P1. Every history-shrinking feature re-implements "cut at a safe boundary", and each gets it wrong differently (11)
`langchain#33245`, `#38352`, `#34794`, `langgraph#6302`, `autogen#7955`, `Roo-Code#11029`, `continue#13383`, `openai-agents#5507`, `#6007`, `claude-code#108706`, `agno#9960`.

Trimming, summarization, session windows, pruning and compaction are separate code paths, often several per framework, each with its own cut heuristic (count from the end, pop the middle, drop from the front, keep the trailing tool sequence). The validity grammar they must preserve is larger than "tool call paired with result": reasoning item adjacent to its output (`#5507`, `agno#9960`), no cut inside an open thinking turn (`langchain#34794`), at least one user message survives (`continue#13383`), nothing inserted inside a signed span (`claude-code#108706`). Fixes are whack-a-mole: `openai-agents#4322` fixed the leading-orphan-output half of the window problem, `#5507` is the reasoning half, `#6007` is the same bug behind a wrapper. `langchain#38352` shows that a function literally named `_find_safe_cutoff_point` was unsafe.

Unique to agents: the request is a derived artifact of a long-lived, growing state. Failures are intermittent by cut position ("roughly one turn in five") and only appear after the conversation outgrows a threshold, so they pass short tests.

### P2. The poisoned session: a transient becomes permanent because the request *is* the state (19)
`openai-agents#4727`, `#5642`, `codex#44604`, `#52834`, `#42088`, `#41338`, `#62809`, `#48870`, `opencode#57373`, `#56296`, `adk#3971`, `#8241`, `agno#7341`, `cline#14965`, `opencode#60038`, `Roo-Code#11029`, `claude-code#106148`, `OpenHands#14287`, `cline#9092`.

In a classic client/server API a 400 is local to one request. Here the offending item is persisted and replayed on every later turn, so retry is useless (`retryable=false`, "every fork of it fails"). Two aggravations stood out:
- **Recovery needs the poisoned payload.** The escape hatches (summarize, compact) send the same history and fail the same way (`claude-code#106148`, `codex#41338`, `#62809`, `#48870`).
- **Server-managed history removes the client's ability to repair.** With `conversation_id` the dangling call lives on the server (`openai-agents#5642`).

### P3. A "turn" is not committed atomically; every exit path between call and result is its own bug (13)
`langgraph#6726` (cancel), `adk#3971` (process death, client disconnect), `openai-agents#5642` (max_turns), `#6091` (cancel/timeout), `#4125` (guardrail trip), `adk#8241` (sub-agent exception), `opencode#57373` (provider 5xx), `agno#9373` (HITL pause), `codex#44604` (race), `codex#52834` (injected notice), `langgraph#5277` (handoff inside a parallel batch), `langgraph#4397` (approval re-entry), `claude-code#8763`.

Frameworks close these one at a time; fixes are scoped to the path reported ("#4160 fixed this path for sessions only"; "a distinct surviving vector, not the interrupted-call vector that fix covered"). Parallel tool calls widen the window: a batch has N completion times and anything the runtime appends in between (a notice, a handoff, the next request) splits it.

There are two repair philosophies, and both have costs. Stripping orphans keeps the request valid but erases the fact that a side-effecting tool ran (`openai-agents#6091`). Synthesizing an "aborted" result keeps the fact but must run at the send boundary, not only on history rebuild (`codex#46193`).

### P4. "OpenAI-compatible" is a family of dialects; the reference backend's leniency hides the bug (15)
`OpenHands#14287` (strict alternation), `langgraph#6578` (last role), `openai-agents#1605` (tool `name`), `opencode#60292` (empty assistant), `continue#13383` (needs a user turn), `codex#42088`, `#52834`, `#44604` (strict Responses relays), `opencode#65448` (trailing model turn), `crewAI#4798` (prefill), `agno#10887` (id charset), `agno#5844` (extra schema keys), `adk#7977` (role names), `openai-agents#3709` (response_format + tools), `OpenHands#18637`.

Frameworks are tested against the vendor-hosted API, which tolerates shapes that template-driven servers (vLLM, SGLang, Ollama renderers) and strict relays reject. Blame is systematically contested, and strict-backend reports are the ones that die: closed as expected (`langgraph#6578`), declined as a server limitation (`openai-agents#3709`, `#1790`), or closed by stale bots without human triage (`OpenHands#14287`, `crewAI#4798`, `crewAI#4381`). The grammar also moves under the client: a model upgrade turned a tolerated shape into a 400 (`crewAI#4798`, `opencode#65448`).

Surprising: the same malformed request is a 400 on one model and a *silent empty success* on its predecessor (`opencode#65448`). Leniency does not mean the request worked.

### P5. Histories are not portable across models, and delegation, fallback and cheap-model compaction all move them (17)
`openai-agents#569`, `#2503`, `#1605`, `#5451`, `codex#33551`, `#34833`, `#17598`, `agno#5713`, `#10887`, `#9960`, `langchain#42010`, `Roo-Code#11785`, `#11716`, `cline#14965`, `Roo-Code#12196`, `opencode#64352`, `claude-code#98516`.

What fails to transfer: reasoning items and their adjacency rules, encrypted or signed blocks, tool-call id formats, vendor-private item types, content shape, placeholder ids, even model-id namespaces. Three observations:
- The cheapest design choice (use a small model for compaction, titles or sub-agents) is exactly what crosses the boundary. One project **removed** the dedicated condensing model because of it (`Roo-Code#11785`).
- Multi-agent protocols are starting to depend on vendor-private wire features, which makes delegation provider-bound and its failure silent (`codex#34833`: child spawned correctly, sees an empty task).
- Protocol and model selection is inherited implicitly through the agent tree (`codex#33551`: version fixed by the root's first model; `claude-code#98516`: child inherits the parent's regional prefix; `opencode#64352`: parent inherits the child's model). Classic APIs have no analogue of configuration flowing along a dynamic spawn tree.

### P6. Overflow recovery depends on recognising each backend's error dialect (9)
`codex#48870` (HTTP 400 vs in-stream event), `opencode#56296` (unknown wording, advertised limit wrong), `crewAI#4381` (pattern list is OpenAI-only), `claude-code#106148` (bytes, not tokens), `langchain#41155` (retry on deterministic overflow), `crewAI#8488`, `#8316`, `goose#11318`, `goose#13638` (inverse: parse error mislabelled as token limit).

Compaction is triggered by string or shape matching on the provider's rejection. An unrecognised overflow falls into the generic retry path and resends a byte-identical request. `goose#11318` is the cleanest "nobody is wrong" case: the request fits by 14 tokens, the server truncates output, and the maintainer calls it "arguably correct behavior at every layer" while the agent stops mid-task.

### P7. Truncated, empty or failed output is accepted as success, and the model in the loop papers over it (11)
`openai-agents#4885`, `langchain#41285`, `#41323`, `adk#8127`, `opencode#60292`, `#65448`, `autogen#7115`, `cline#15323`, `smolagents#2923`, `#2683`, `codex#34833`.

`finish_reason=length`, empty content, half-streamed JSON and an empty summary all have a syntactically valid encoding, so they flow down the happy path. An earlier fix usually handled the *exception* case and left success-with-garbage untouched (`langchain#41323`, `adk#8127`). In an agent loop the consumer of the corrupt value is a model, which does not crash: it executes a tool with half its arguments (`langchain#41285`), continues from an empty summary, or answers "I have no assignment". This is the main source of SILENT records in this slice.

### P8. Stream and non-stream paths (and sibling adapters) persist different histories for the same model turn (7)
`openai-agents#4727`, `#5451`, `#4125`, `#3861`, `#4885`, `codex#7628`, `cline#15323`.

Item order, placeholder ids, incomplete-call handling and truncation handling differ between the stream assembler and the non-stream parser, or between adapters for the same wire format. Nothing fails on the turn that produced the history; the failure is at replay. This is the cheapest class to catch: feed one scripted turn through each path and diff the persisted history.

### P9. The framework's accounting is in the wrong unit or uses the wrong number (7)
`codex#41338` and `claude-code#106148` (tokens vs bytes), `crewAI#8488` (chars/4), `langchain#41166` (tool-call args not counted for list content), `opencode#56296` (advertised vs enforced window), `Roo-Code#12279` (`max_tokens` = whole window), `codex#5775` (meter stuck with a local provider).

The images case is the sharpest: a token-budget compactor has no incentive to evict the items that are cheapest per token and most expensive per byte, so a correct compaction leaves the request oversized.

### P10. Repairs are provider-specific and break the next provider (6)
`langchain#40853` (repair for OpenAI-style providers creates an orphan `tool_result` on Anthropic), `Roo-Code#11716` (signature bypass string accepted by one Gemini endpoint, rejected by another), `adk#7977` (Gemma-4 role workaround breaks an OpenAI-compatible endpoint), `openai-agents#4727` then `#5342`, `opencode#60292` (truncation recovery creates an empty assistant turn), `codex#62809` (capability keyed on display name).

Compatibility logic is keyed on model-name substrings, provider display names and allow-lists (`_is_gemma4_model`, `name == "OpenAI"`, a reasoning-model prefix list in `agno#9960`). Each new model or gateway is a silent misclassification.

### What is specific to agentic systems, compared with classic client/server API bugs

1. **State lives in the request.** The client replays its entire accumulated state on every call, so input validation errors are sticky, retries are pointless, and the recovery path shares the fault (P2).
2. **The request grammar is context-sensitive, per-backend, undocumented in one place, and versioned by model.** It is enforced partly by JSON schema, partly by a Jinja template or renderer, partly by the model's training. No framework in this slice validates against it at the send boundary; all discover it one 400 at a time (P1, P4).
3. **Dynamic control flow writes the history.** Cancellation, limits, guardrails, approvals, sub-agent failures, parallel completion order and runtime-injected notices each append or omit items; the set of reachable histories is the product of these, and tests cover the diagonal (P3).
4. **Delegation makes configuration and history flow along a runtime tree across provider boundaries** (P5). The bugs are in what is inherited implicitly.
5. **The consumer of a corrupted response is a model, so corruption degrades instead of crashing** (P7). Second-order effects seen: repeated side effects after orphan stripping (`openai-agents#6091`), tool loops without the task after the user turn was pruned (`continue#13383`), a model calling a tool it saw in shared history but does not own (`autogen#6859`), and a loop that stops because the tool list vanished on the turn after a tool result (`continue#13254`). These are routinely misread as "the model is weak".
6. **Long-horizon triggers.** Many of these need turn N in the hundreds, a 30 MB payload, or a 270k-token history. They are invisible to unit tests and expensive to reproduce live, which is partly why reports arrive as offline probes.

### Checks that would have caught most of this slice

| Check | Records it covers |
|---|---|
| Per-backend history well-formedness validator at the single send function (pairing, adjacency, role order, last role, non-empty, id charset and uniqueness, known item types) | 1-19, 25-33, 35 |
| Property test: apply every history transform at every cut point of recorded valid traces, then validate | 1-8 |
| Fault injection at every await between tool call and persisted result (cancel, timeout, limit, exception, kill), then validate stored history and next request | 20-26 |
| Differential: stream vs non-stream, adapter vs adapter, resume vs continue, on one scripted turn | 8, 9, 43, 45 |
| Cross-backend replay: history produced on backend A replayed on backends B..N (including the compaction and sub-agent models) | 27-37 |
| Inject `finish_reason=length`, empty content, truncated tool JSON, empty or refused summary | 16, 17, 42-44 |
| Inject overflow in each backend's dialect and transport; assert the next request differs and is smaller | 38-41, 46, 49 |
| Dual budget (tokens and bytes) and `input + max_tokens <= window` at send | 48-50 |

### Notes on the data itself

- Of the 50 main records, by my reading about two thirds were observed against a live backend and about one third are offline probes or source-inspection reports (flagged in the record where the issue makes it clear). In the appendix the probe share is higher. Maintainers now ask for live evidence before accepting (`openai-agents#4885`, `#3861`, `#5342`, `#5642`). A study should report both populations and not treat probe reports as incidence data.
- Several repos gate fixes behind contributor policy (PR creation limited to collaborators; PRs auto-closed without assignment), so "open with five closed PRs" is common and does not indicate a hard bug.
- Stale-bot closure correlates with self-hosted or strict-backend reports in this sample (`OpenHands#14287`, `crewAI#4798`, `crewAI#4381`, `openai-agents#1790`, `cline#9092`).
- One retraction (`goose#13344`) is a reminder that misattribution across the chain goes both ways: the reporter's own gateway dropped the field.
