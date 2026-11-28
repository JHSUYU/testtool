# vLLM OpenAI-compatible frontend: agent-chain bug records

Scope: bugs in the chain between agent frameworks/clients and the vLLM serving frontend (tool/reasoning parsers, chat-template rendering, streaming SSE, Responses and Anthropic Messages surfaces). Inference-engine backend bugs are excluded.

Collected 2026-11-22. All URLs are `https://github.com/vllm-project/vllm/issues/N` (GitHub redirects to `/pull/N` for PRs).

## Method and honesty notes

- Candidate titles came from 7 GitHub search-API calls (about 600 titles). Every record below was then opened as an HTML page and read: issue body, the first few comments, and the linked-PR metadata that the issue page embeds.
- **What "read" means here.** For issues: body (long code blocks and environment dumps elided) plus up to about 6 comments. Long threads (for example #38603 with 25 comments, #39056 with 25, #28635 with 26) were **not** read to the end, so a later resolution may be missing. For PRs: description and first review comments only. **No diffs were read**, so every root cause is "as stated in the issue, a comment, or a PR description", never "verified in code".
- PR state comes from page metadata (`MERGED` / `CLOSED` = closed without merge / `OPEN` / `DRAFT`). A PR listed as "linked" under an issue was not opened unless it also appears in the "PRs opened and read" list at the end; its state is from the issue page's linked-PR metadata.
- Several issues are closed "completed" while every linked fix PR is closed unmerged (#39614, #39885, #54701, #39584). The actual fixing commit is then unknown to me unless a comment names it.
- Many 2026 reports state they were drafted with AI assistance, and several contain diagnoses that were later retracted or disputed in the thread (#57324, #51679, #55495, #56022). I flag those per record.
- Quotes are verbatim from the page text I read (markdown emphasis kept).
- Titles are shortened (the `[Bug]:` prefix and some model names dropped), not reworded.
- I call someone a "maintainer" when they triage or close issues in the threads I read. I did not verify roles.
- Totals: 53 issue pages and 13 PR pages opened and read; 45 full records (one covers an issue plus its PR); 5 more PRs checked for title and state only.

Symptom classes used: **CRASH/5xx**, **4xx** (rejection), **HANG/LOOP**, **SILENT** (dropped or wrong content, malformed tool call, model sees wrong prompt), **QUALITY** (degradation).

---

## A. Multi-turn history re-rendering (chat template x message normalization)

### A1. vllm#54337 — Assistant `content=null` + `tool_calls` renders literal "None" into chat template context
- State: closed (completed), 2026-08-29. Linked fix PR #54368 is still OPEN per issue metadata, so what closed the issue is unclear.
- Components: chat-template x message normalization (`_postprocess_messages`) x client history format.
- Trigger: multi-turn; history must contain assistant turns with `content: null` and `tool_calls` (the standard OpenAI agent shape). GLM templates that render `{{ content }}`. Worsens with the number of tool turns (8-20). Any client.
- Symptom: SILENT then QUALITY/LOOP (repetition loops consuming `max_tokens`).
- Root cause (issue body): `content=None` reaches `apply_chat_template` unnormalized and Jinja stringifies it, giving `<|assistant|><think></think>None<tool_call>...` on every prior tool turn.
- Quote: "Every tool-calling turn injects one literal `None` token-sequence into the context."
- Check: render any legal history and grep the prompt for Python reprs (`None`, `True`, `[{'type':`); prompt-containment/"no foreign tokens" oracle on the detokenized prompt.

### A2. vllm#39614 — GLM-5.1: tool result content replaced with `<tools>\n</tools>` when `--chat-template-content-format` is auto
- State: closed (completed), 2026-04-12. Linked PR #39630 CLOSED unmerged; two commenters confirm it no longer reproduces on a later nightly.
- Components: content-format auto-detection (string vs list-of-parts) x chat-template tool-message branch.
- Trigger: multi-turn; history has a `tool` message with plain string content. No streaming needed. Default flags.
- Symptom: SILENT (model never sees the tool result; "responds as if the tool returned no data").
- Root cause (issue body + PR #39630 description): `auto` resolved to `openai` format for this template, so the tool message's string was wrapped into `[{"type":"text",...}]`; the template's `m.content is string` test failed and its else-branch (meant for structured results matched by tool name) emitted an empty wrapper.
- Quote: "The tool result content (`"15°C, partly cloudy"`) is entirely absent."
- Check: prompt-containment oracle (every tool-result string in the request must appear in `/tokenize` + `/detokenize` output). The reporter found it exactly this way.

### A3. vllm#43851 — GLM chat template crashes when tool_call `arguments` is the string `"null"`
- State: closed (completed) by PR #43862 (MERGED per issue metadata), 2026-05-28.
- Components: client echo of assistant turn x argument post-processing x chat template.
- Trigger: multi-turn; history has an assistant tool call to a zero-argument tool whose `arguments` is the JSON string `"null"`. Passes Pydantic validation.
- Symptom: 4xx (`400 'None' has no attribute 'items'`), on every subsequent turn.
- Root cause (issue body): arguments string is JSON-decoded to `None` before templating; the template iterates `.items()` on it.
- Quote: "the client echoes the assistant turn back verbatim on the next round, and `arguments` ends up as the string `"null"`."
- Check: history well-formedness fuzzing of `arguments` (`"null"`, `""`, `"{}"`, `"[]"`, double-encoded) through each shipped template.

### A4. vllm#17643 — Error in Mistral chat template validation after function calling
- State: closed (completed) by PR #17644 (MERGED), 2025-05-05.
- Components: chat-template role-alternation check x tool messages.
- Trigger: multi-turn; second request after a tool call (assistant tool_call + tool result in history). OpenAI SDK.
- Symptom: CRASH on turn 2 (`jinja2.exceptions.TemplateError`).
- Root cause (PR #17644 description): the template's user/assistant alternation validation did not filter tool-related messages before checking alternation.
- Quote: "jinja2.exceptions.TemplateError: After the optional system message, conversation roles must alternate user/assistant/user/assistant/..."
- Check: render a canonical tool-loop history (user, assistant+tool_calls, tool, assistant, user) through every shipped template.

### A5. vllm#10900 — tool_chat_template_mistral_parallel.jinja does not trim tool_call_id to 9 digits when using async stream
- State: closed (completed) by PR #10979 (MERGED), 2024-12-04.
- Components: streaming tool-call ID generation x chat-template ID validation on the next turn x client (LangGraph `astream`).
- Trigger: multi-turn; turn 1 must be **streamed**; turn 2 replays the streamed tool_call id. Works when turn 1 is non-streaming.
- Symptom: CRASH on turn 2 (template raises: id "must be a-z, A-Z, 0-9, with a length of 9").
- Root cause (PR #10979 description): "Mistral tool call id generation is inconsistent between stream/non-stream and causes failures".
- Quote: "The tool_chat_template_mistral_parallel.jinja correctly corrects the tool_call_id to 9 characters when it is called synchronously ... But not if it is called in the async stream"
- Check: stream vs non-stream differential on tool_call **id format**, plus feeding the server's own streamed output back as history.

### A6. vllm#32768 (PR) — preserve native tool call ID in multi-turn tool calling
- State: MERGED 2026-01-27 (opened 2026-01-21). No issue page read for it.
- Components: tool-parser (kimi_k2) x serving layer ID generation x next-turn template.
- Trigger: multi-turn; models whose template expects their own ID format (e.g. `functions.get_weather:0`) in the tool result.
- Symptom: SILENT/QUALITY (model cannot match results to calls).
- Root cause (PR description): the parser extracted the native ID but the serving layer discarded it and generated a random one.
- Quote: "`_parse_tool_calls_from_content()` was discarding the native tool call ID parsed by the tool parser, and the serving layer was generating random IDs instead."
- Check: round-trip: parse(model output) -> response -> history -> render; rendered call must equal the original model output.

### A7. vllm#54964 (PR) — Stop double-encoding tool call arguments
- State: OPEN (opened 2026-09-02). A reviewer reports the new tests fail on base and pass on head.
- Components: hermes tool-parser x history post-processing guard (`_postprocess_messages`) x chat template.
- Trigger: multi-turn; a model (Granite 4) that emits `arguments` as an already-serialized JSON string.
- Symptom: SILENT (previous turn's arguments replaced by `{}` in the replayed prompt); only a server log line.
- Root cause (PR description): parser serializes the string again; on the next turn the post-processor decodes once, finds a `str` instead of a dict, and coerces it to `{}`. That guard was itself added by an earlier fix (#48922).
- Quote: "The arguments are silently dropped from the replayed conversation history, so multi-turn tool calling loses the previous turn's arguments."
- Check: parser output `arguments` must JSON-decode to an object; prompt-containment of prior arguments on turn 2.

### A8. vllm#56022 — Assistant message contains both non-empty content and tool_calls in Agent loop, with persistent failure after first occurrence
- State: open, 2026-09-09. Linked PR #56315 OPEN. **Diagnosis disputed.**
- Components: DeepSeek-V4 tool parser x history encoding (`deepseek_v4_encoding.py`).
- Trigger: multi-turn agent loop; one turn where the model emits prose before the DSML tool-call block.
- Symptom: QUALITY (every later tool turn repeats the prose+tool_call shape).
- Root cause: unresolved. The reporter suspects parser state leaking across requests. PR #56315 instead attributes it to in-context imitation: the history renders prose immediately before the tool-call block and the model copies it. A maintainer notes content together with tool_calls is legal in the OpenAI schema; a reviewer notes the official DeepSeek encoder preserves that content, so suppressing it diverges from the reference.
- Quote: "After this first occurrence, every subsequent tool‑calling turn in the same session suffers the same corruption until the server is restarted."
- Check: none obvious (needs a model-in-the-loop multi-turn eval). "Until the server is restarted" conflicts with the in-context explanation, so treat this record as low confidence.

### A9. vllm#38488 — `reasoning_content` silently dropped on incoming assistant messages
- State: open, 2026-03-29. Comments say PR #42664 [title+state only: MERGED 2026-05-21] restored it for `/v1/chat/completions`; offline `LLM.chat()` reportedly still drops it.
- Components: client SDK field naming (Vercel AI SDK, OpenCode, LiteLLM) x request parsing x chat template.
- Trigger: multi-turn; history has assistant messages carrying `reasoning_content` (the old field name). Interleaved-thinking models (MiniMax-M2) in tool chains.
- Symptom: SILENT then QUALITY.
- Root cause (issue body): after the `reasoning_content` -> `reasoning` rename, a compatibility fix restored the old name on output only; the input parser reads only `reasoning`. A maintainer first answered that `reasoning_content` "is no longer supported"; it was restored after another contributor hit it with LiteLLM-based clients and opened the PR.
- Quote: "The existing test (`test_multi_turn_tools_and_reasoning`) doesn't catch this because it round-trips via `choice.message.model_dump()`, which uses the output field name `reasoning`."
- Check: planted-canary oracle (the reporter's repro injects a secret into prior reasoning and asks for it); differential over field aliases real clients send.

### A10. vllm#33616 — `reasoning_content` to `reasoning` rename caused regression in chat templates expecting `reasoning_content`
- State: closed (completed) by PR #33635 (MERGED), 2026-02-02.
- Components: API field rename x model chat templates (GLM, Kimi K2) that read `message.reasoning_content`.
- Trigger: multi-turn with prior reasoning in history; interleaved-thinking templates.
- Symptom: SILENT then QUALITY.
- Root cause (issue body): the rename was meant for the chat-completion API surface but also changed the key handed to Jinja templates, which still look for `reasoning_content`.
- Quote: "It's unlikely many models will be updated to fix this change and will silently degrade in performance."
- Check: prompt-containment of prior-turn reasoning for templates that reference it.

### A11. vllm#27703 — GLM-4.5 reasoning parser fails in multi-turn conversations with tool calls
- State: closed (completed), 2025-10-29. Reporter confirms fixed in 0.11.2; a commenter attributes the fix to PR #25355 [title+state only: MERGED 2025-09-26, "Improve GLM4 MoE Reasoning Parser's is_reasoning_end Condition"].
- Components: reasoning-parser state x chat-template rendering of history.
- Trigger: multi-turn (turn 3+, after a tool execution); **streaming only** according to a commenter who tested both modes at temperature 0.
- Symptom: SILENT (`<think>` text in `content`; one commenter also saw a tool call with no name).
- Root cause (comment, in Chinese, my paraphrase): the GLM template adds think tags to prior assistant messages, and vLLM decides whether reasoning has already ended by checking whether the **prompt** contains the end-of-think token. With history present that is true before generation starts.
- Quote: "fails to properly separate reasoning from content in Turn 3+ of conversations involving function/tool calls"
- Check: stream vs non-stream differential on a history that contains prior reasoning and tool results.

### A12. vllm#39885 — `--reasoning-parser gemma4`: streaming leaks reasoning into content after tool results in multi-turn conversations
- State: closed (completed), 2026-04-15. All three linked PRs (#39898, #40006, #42875) CLOSED unmerged per issue metadata; actual fix unknown to me (thread not read to the end).
- Components: streaming serving path x reasoning-parser x tool-parser x chat template variant.
- Trigger: multi-turn; history must have assistant tool_calls followed by a tool result; streaming; `tool_choice` auto. Reported only on the MoE (A4B) model variant; another contributor could not reproduce on the dense variant.
- Symptom: SILENT (reasoning arrives in `delta.content` starting with the literal word "thought").
- Root cause (comment, plausible but unconfirmed): the streaming handler has separate branches per tool_choice mode, and the `auto` branch calls the tool parser without first running the reasoning parser.
- Quote: "The leak does NOT happen on the first turn (only after tool results are in the conversation)"
- Check: stream vs non-stream differential on turn 2+.

### A13. vllm#50512 — Inkling tool call leaks as content in multi-turn streaming (turn-initial tool call)
- State: closed (completed) by PR #50528 (MERGED), 2026-07-31.
- Components: unified parser engine (reasoning pass -> tool pass) x streaming.
- Trigger: streaming; an assistant turn that begins directly with a tool call and no thinking block. A commenter corrects the title: the discriminator is not turn count but whether the turn opens with a thinking block (multi-turn merely makes that likely).
- Symptom: SILENT (raw tool markers in `delta.content`, `tool_calls == []`); the agent loop stops.
- Root cause (issue body + fix title): the reasoning pass hands the tool pass reconstructed text whose token-id slice lacks the marker that starts the tool block; the fix emits REASONING_END for tool calls that follow no thinking block.
- Quote: "when an assistant turn in a **multi-turn** conversation begins *directly* with a tool call (no leading text), the Inkling tool-call block leaks into `delta.content` as raw markers and `tool_calls` stays empty"
- Check: stream vs non-stream differential; the issue's own trigger matrix is exactly that test.

### A14. vllm#66300 — llama3.2_pythonic and toolace chat templates render string arguments unquoted, so the pythonic parser drops the call
- State: open, 2026-11-07. Linked PR #66326 OPEN. Sibling reports #66298, #66302, #66729 [title only] describe the same class in other shipped templates.
- Components: shipped example chat-template x its paired tool-parser.
- Trigger: multi-turn; history contains an assistant tool call with string arguments. No model needed to show it.
- Symptom: SILENT (history shows the model a malformed call; a model imitating it produces output the parser returns as plain content).
- Root cause (issue body): the template renders `city=Paris` (a bare name); the paired parser uses `ast.parse` and rejects non-literals.
- Quote: "`city=Paris` is a bare name, not a Python literal."
- Check: "parser cannot parse what the template itself renders": render a tool call via the template, feed it to the paired parser, compare.

### A15. vllm#66383 (PR) — Reject orphan tool results
- State: OPEN (opened 2026-11-08), merge conflicts.
- Components: request validation x all API surfaces (Chat, Responses, Anthropic, Harmony).
- Trigger: multi-turn; a tool result whose `tool_call_id` matches no prior call (typical after client-side history truncation or compaction).
- Symptom: SILENT today (rendered anyway); the PR turns it into a typed 4xx.
- Root cause (PR description + reviewer): no generic check exists, and the per-model checks that do exist disagree.
- Quote: "vLLM already has this check for some models, and they use different rules"
- Check: history well-formedness; differential vs the reference APIs, which reject such requests according to the PR.

### A16. vllm#52741 — OpenAI `strict` flag on tool definitions is rendered into the model-visible chat template
- State: open, 2026-08-18. Linked PR #52746 CLOSED unmerged.
- Components: request schema (server-side directive) x chat-template tools block.
- Trigger: any request whose tools carry `strict` (either value). The behavioural effect was seen only with a realistic 24-tool agent payload; not with 2, 3 or 6 tools.
- Symptom: SILENT, with QUALITY loss on v0.24.0 (0/5 clean tool calls vs 15/15 on v0.27.1 for the same payload).
- Root cause (issue body): the `strict` field is passed through to `apply_chat_template()` and serialized inside `<tools>`, adding 5 prompt tokens in the single-tool repro and changing what the model sees. On v0.27.1 the leak persists but the behavioural symptom is gone.
- Quote: "The behavioural symptom is gone; the reported defect is not."
- Check: metamorphic test: toggling a server-side-only request field must not change `/tokenize` output.

---

## B. Responses API (stateful and stateless multi-turn)

### B1. vllm#43244 — `previous_response_id` drops function_call/function_call_output from stored context
- State: open, 2026-05-20. Linked PR #43247 CLOSED unmerged (put on hold). A commenter re-confirms on a 2026-11 nightly.
- Components: Responses store x history reconstruction (`construct_input_messages`).
- Trigger: multi-turn via `previous_response_id`; the previous response contained a tool call. Store enabled.
- Symptom: SILENT (the tool result reaches the model without the call it answers; the model has no memory of the tool use).
- Root cause (comment): rehydration iterates only `ResponseOutputMessage` items.
- Quote: "it only iterates `ResponseOutputMessage` items from `prev_response_output`, skipping `ResponseFunctionToolCall` entirely."
- Check: equivalence of stateful (`previous_response_id`) vs stateless (inline history) rendering via `/tokenize`.

### B2. vllm#33089 — Support multi-turn conversation for OpenAI Responses API
- State: open, 2026-01-26 (filed as a feature request; a commenter on #43244 says a contributor confirmed it as a vLLM bug).
- Components: client (Codex CLI, opencode) x Responses request validation.
- Trigger: second request of any conversation; history holds assistant output items without `id`/`status`.
- Symptom: 4xx (178 Pydantic validation errors).
- Root cause (comment): clients drop `id`/`status` when echoing assistant messages; vLLM validates against SDK types where they are required, so the item matches none of the union variants. The real API accepts it.
- Quote: "at the very second request, vLLM fails and returns **validation errors**"
- Check: differential request-acceptance vs the reference API using recorded real-client traffic.

### B3. vllm#45273 — v0.19.1 `/v1/responses` fails for multi-turn Codex requests (GLM-5.1)
- State: open, 2026-06-11. No linked PR. Reporter says fixes exist on main and proposes a backport.
- Components: client (Codex) x Responses validation x Responses-to-chat conversion x tool-parser.
- Trigger: multi-turn Codex session; three distinct failures as history grows.
- Symptom: 4xx, then CRASH/5xx, then mid-stream crash.
- Root cause (issue body): (1) assistant history items rejected by validation (same as B2); (2) `item.content[0].text` raises IndexError on an assistant item with empty content; (3) the GLM tool parser reads `tool.function.name`, but the Responses path passes `FunctionTool` objects that have `tool.name`.
- Quote: "Responses API passes `FunctionTool` (`tool.name`), but `Glm4MoeModelToolParser` / `Glm47MoeModelToolParser` expect Chat Completions format (`tool.function.name`)"
- Check: run every tool parser under every API surface (surface x parser matrix); replay recorded client sessions.

### B4. vllm#55495 — truncated `arguments` string with a leaked `</parameter` tag; the Responses API then rejects every later request
- State: open, 2026-09-05. Linked PR #55497 OPEN. **Root-cause location disputed.**
- Components: tool-parser or Responses serialization (unclear) x Responses input validation on the next turn.
- Trigger: multi-turn (failed after five good turns); a tool call whose argument value contains a newline and `$`; client Codex CLI via a relay; n-gram speculative decoding enabled.
- Symptom: SILENT malformed tool call (97-character non-JSON `arguments`), then 4xx (`400 Expecting value`) on every later request of that conversation.
- Root cause: unresolved. The reporter blames `qwen3_xml`. A commenter ran the parser offline on the same payload, got valid JSON on two versions, and argues the corruption happens after the parser.
- Quote: "the parser should not emit a string that is not JSON; and the Responses endpoint then rejects the conversation it produced."
- Check: output invariant "emitted `arguments` parses as JSON unless finish_reason says truncated"; self-consistency "the server must accept its own output as history".

### B5. vllm#49281 — `reasoning.context` has no effect on input; prior-turn reasoning is re-rendered and re-verbalized as `<think>`
- State: open, 2026-07-21. Linked PR #49284 OPEN (draft at the time of the comment).
- Components: Responses input conversion x reasoning-parser x template.
- Trigger: multi-turn; history holds a prior `reasoning` item with plaintext content; gateway tool loops.
- Symptom: SILENT (reasoning appears twice: once as reasoning, once as `<think>` markup inside the visible answer).
- Root cause (issue body): prior reasoning items are rendered back into the input, and the request field that would drop them is parsed but never honored.
- Quote: "vLLM reads `reasoning.effort` but never `reasoning.context`"
- Check: output invariant "no reasoning markers in visible output text"; accepted-but-ignored request-field audit.

### B6. vllm#39584 — AssertionError: Multiple tool calls in one delta is not supported (Responses API streaming)
- State: closed (completed), 2026-04-11. Linked PRs #39586, #39600 CLOSED unmerged; PR #39626 "Fix Responses API streaming for multiple auto tool calls" [title+state only: MERGED 2026-04-14] is the likely fix.
- Components: Responses streaming event generator x tool-parser delta shape.
- Trigger: streaming; parallel tool calls; several calls landing in one delta (reporter: worse with speculative decoding). Goes away with a different parser (`qwen3_coder`).
- Symptom: CRASH mid-stream.
- Root cause (issue body): a hard assertion that each delta holds exactly one tool call. The reporter adds that `parallel_tool_calls: false` did not prevent it.
- Quote: "assert len(pm.tool_calls) == 1, ( "Multiple tool calls in one delta is not supported" )"
- Check: re-chunking fuzz (feed the same token stream to the streaming path with random delta boundaries).

---

## C. Anthropic Messages endpoint (`/v1/messages`) and Claude Code

### C1. vllm#38738 — Anthropic Messages API + Mistral model: "Invalid assistant message" on multi-turn tool calling
- State: closed (not planned, stale), 2026-04-01. Linked PR #38785 CLOSED unmerged.
- Components: Anthropic-to-OpenAI conversion x Mistral tokenizer validation. Client: Claude Code.
- Trigger: multi-turn; second request carrying tool results.
- Symptom: CRASH on turn 2 (`TokenizerException: Invalid assistant message: role='assistant' content='' tool_calls=None prefix=False`).
- Root cause (issue body): the adapter synthesizes an empty assistant message during conversion, and mistral-common rejects it. The reporter notes the earlier fix for A4 "doesn't cover the Anthropic adapter path".
- Quote: "The Anthropic adapter generates an empty assistant message internally during Anthropic-to-OpenAI format conversion that the Mistral renderer then rejects."
- Check: surface x renderer matrix on a canonical tool-loop history.

### C2. vllm#44000 — Claude Code CLI >= 2.1.154 sends ctx/msg/system roles and breaks vLLM Anthropic Messages API validation
- State: closed (completed) by PR #44283 (MERGED), 2026-05-29.
- Components: client version x request validation.
- Trigger: any request from Claude Code >= 2.1.154; `role: "system"` inside `messages[]`. The `ctx`/`msg` roles in the title were never observed, per the reporter's own follow-up.
- Symptom: 4xx before inference.
- Root cause (issue body): the protocol model allows only `user` / `assistant` roles.
- Quote: "The only invalid role I actually observed in my environment is `system` inside `messages[]`."
- Check: replay recorded traffic of each new client release; differential acceptance vs the first-party API.

### C3. vllm#48874 — `/v1/messages` renders system-role messages inside `messages` positionally into the chat template
- State: open, 2026-07-16. Linked PR #52978 OPEN.
- Components: Anthropic conversion x chat-template (follow-on of the C2 fix).
- Trigger: Claude Code >= 2.1.207; request shaped `[user, system]`; long user message. Reproduced by a second user on another model/parser pair.
- Symptom: SILENT then QUALITY (the model continues the trailing system text instead of the task; emits pseudo-XML instead of tool calls).
- Root cause (issue body): after C2 the role is accepted but rendered in place, so the prompt ends on a system block.
- Quote: "the model's context *ends* with a system block instead of the user task"
- Check: structural prompt invariant (last rendered turn before the generation prompt is a user or tool turn).

### C4. vllm#57324 — Claude Code tool search: first request of every session rejected with 400
- State: closed (completed) by PR #57693 (MERGED), 2026-09-17.
- Components: client feature x content-block validation.
- Trigger: Claude Code with tool search enabled; `messages[]` contains `tool_addition` content blocks.
- Symptom: 4xx on the first request of each session (a silent per-session cost; the client recovers).
- Root cause (reporter's correction): the content-block type union does not include `tool_addition`. The original diagnosis (a required `input_schema`) was wrong and was withdrawn after capturing the real request through a proxy.
- Quote: "the request is rejected because `messages[]` contains `tool_addition` content blocks, which `AnthropicContentBlock.type` does not accept."
- Check: replay recorded client traffic. Note that a hand-written repro matched a different 400 on the same endpoint and misled two people.

### C5. vllm#51266 — `/v1/messages` canonicalizes model aliases, causing Claude Code to strip thinking blocks during tool-use loops
- State: open, 2026-08-06. Linked PR #51514 OPEN.
- Components: response `model` field x client-side history management.
- Trigger: server started with several `--served-model-name` aliases; client requests a non-first alias; tool loop with thinking.
- Symptom: SILENT (the client deletes prior thinking blocks from the history it sends next), possibly followed by validation errors.
- Root cause (issue body + comment): the shared serving path always returns the first alias (documented behaviour); the client compares that to the requested name, concludes the model changed, and strips thinking.
- Quote: "thinks the model changed, and removes the previous `thinking` and `redacted_thinking` blocks."
- Check: echo invariant (response `model` equals request `model`). Nothing in the parser or template is involved.

### C6. vllm#52489 — `/v1/messages` crashes when a `tool_result` block contains a `tool_reference` item
- State: open, 2026-08-16. Linked PRs #52498, #52610 OPEN. PR #64971 [title only] may address it.
- Components: Anthropic conversion x chat template. Client: Claude Code with many MCP tools.
- Trigger: multi-turn; history has a `tool_result` whose content includes a `tool_reference`.
- Symptom: CRASH/4xx on every subsequent request of that conversation ("Unexpected item type in content").
- Root cause (issue body): the converter maps `text` and `image` items to OpenAI shapes but appends the raw `tool_reference` dict as tool-message content, which the template rejects.
- Quote: "Once a `tool_reference` block appears anywhere in a conversation's history, every subsequent request in that conversation fails"
- Check: type-closure of the converter (every accepted input block type has a defined template-safe output).

### C7. vllm#45367 — `/v1/messages` streaming: `message_start` drops type/role (`exclude_unset`)
- State: closed (completed) by PR #45376 (MERGED), 2026-06-12.
- Components: SSE serialization x strict client SDK.
- Trigger: streaming only; strict Anthropic SDK client (Claude Code). A contributor's debug output on main showed the fields present, so the affected code path may have been specific to the PR branch the reporter ran.
- Symptom: HANG/LOOP on the client (server logs 200 OK; the client rejects and retries).
- Root cause (issue body + fix): the streaming event is serialized with `exclude_unset`, and `type`/`role` were defaults rather than explicitly set.
- Quote: "Non-streaming requests (plain urllib/curl) work perfectly, which masks the bug in manual testing."
- Check: validate every SSE event against the official SDK's types.

### C8. vllm#65411 — `/v1/messages` renders consecutive assistant messages as separate turns
- State: open, 2026-11-03. Linked PR #65414 OPEN.
- Components: Anthropic conversion x chat template; gateways translating a Responses-style item history (Codex) into Messages.
- Trigger: multi-turn; history has consecutive assistant messages (thinking, text, tool_use as separate messages).
- Symptom: SILENT then QUALITY (the model ends its turn without a tool call).
- Root cause (issue body): the first-party API merges consecutive same-role turns; vLLM converts each to its own message, so the model sees prior turns that end in text with no call and imitates them.
- Quote: "got a `tool_use` back in 7 replies and ended with `end_turn` and no call in 3."
- Check: metamorphic (merged vs split same-role messages must yield an identical prompt).

---

## D. Streaming deltas, chunk boundaries, load

### D1. vllm#32152 and PR vllm#31778 — hermes_tool_parser drops final JSON brace during streaming when tokens are chunked (e.g., MTP enabled); PR: "fixing stream interval > 1 will cause tool call bug"
- State: issue closed (not planned, stale), 2026-01-12. PR #31778 CLOSED unmerged per page metadata (opened 2026-01-06). I did not find what finally fixed it.
- Components: streaming tool-parser x delta coalescing (`--stream-interval`, multi-token prediction, engine output coalescing).
- Trigger: streaming; more than one token per delta, in particular end-of-arguments and `</tool_call>` in the same delta. No multi-turn needed.
- Symptom: SILENT malformed tool call (missing final `}`, or `Tool: None, Args: ''`).
- Root cause (issue body + PR description): the parser's "closing" case returns early assuming one token per delta, so characters sharing a delta with the end tag are never emitted. A reviewer on the PR adds that the engine can produce such deltas on its own.
- Quote: "this can in theory happen even without stream_interval set, because the async engine may coalesce multiple outputs when the streamed api response processing can't keep up."
- Check: re-chunking fuzz; concatenated streamed `arguments` must equal the non-streaming `arguments`.

### D2. vllm#28635 and PR vllm#30437 — Streaming causes missing or scrambled tokens with GPT-OSS
- State: closed (completed) by PR #30437 (MERGED 2026-01-09); issue 2025-11-13.
- Components: harmony streaming path x multi-token engine outputs.
- Trigger: streaming; concurrency (the PR's repro runs 5 concurrent clients in a loop). Non-streaming is correct.
- Symptom: SILENT (dropped tokens in streamed text).
- Root cause (PR description): the streaming handler used only the last token when the engine yielded several at once.
- Quote: "when the engine yields more than one token at a time, only the last token is used."
- Check: per-request invariant "concatenated deltas equal final text". The PR's own test compares the two inside one stream under concurrency.

### D3. vllm#54701 — kimi_k2 streaming tool parser intermittently emits empty tool_calls deltas under concurrent load
- State: closed (completed), 2026-09-01. Linked PR #55975 CLOSED unmerged.
- Components: streaming tool-parser x load-dependent delta boundaries.
- Trigger: streaming; 6-14 concurrent streams (an agent swarm); 5-30% failure per affected batch; never single-stream.
- Symptom: SILENT (no tool name or arguments on the wire; one captured stream had 1,979 consecutive empty deltas).
- Root cause (reporter's traceback): `prev_tool_call_arr[self.current_tool_id]` is indexed before an entry exists; a broad `except` logs and continues, so the stream goes on with empty deltas.
- Quote: "never reproduced single-stream (37+ clean runs), reproduces readily when 6–14 requests stream concurrently"
- Check: re-chunking fuzz; stream vs non-stream differential under load; treat swallowed parser exceptions as failures.

### D4. vllm#43221 — Streaming reasoning tokens truncated when `</think>` and `<tool_call>` appear in the same delta
- State: closed (completed), 2026-05-20. Linked PR #43649 CLOSED unmerged; a maintainer points to PR #42691 [title+state only: MERGED 2026-05-23, "Fix reasoning dropped on streaming boundary deltas"].
- Components: reasoning-parser x tool-parser composition (`DelegatingParser.parse_delta`) x multi-token deltas.
- Trigger: streaming; thinking and tool calling both on; multi-token prediction; boundary inside one delta.
- Symptom: SILENT (last reasoning tokens lost).
- Root cause (issue body): the two parsers run sequentially on the same delta, and the tool parser's result replaces the reasoning parser's.
- Quote: "its return value directly **overwrites** the `delta_message` variable, losing the previously extracted reasoning content"
- Check: re-chunking fuzz across phase boundaries; stream vs non-stream differential.

### D5. vllm#42683 (PR) — streaming tool-call serializer drops the first args chunk when name and args share a DeltaMessage
- State: MERGED 2026-05-28 (opened 2026-05-14).
- Components: streaming event serializer (`streaming_events.py`; I did not confirm which API surface it serves) x tool-parser delta shape (kimi_k2).
- Trigger: streaming; a parser that emits two `DeltaToolCall` entries (name, then args) in one `DeltaMessage`.
- Symptom: SILENT (first argument chunk missing, giving invalid JSON).
- Root cause (PR description): the serializer looks only at index 0 of the delta's tool-call list.
- Quote: "`emit_delta` in streaming_events.py only inspected delta_message.tool_calls[0] when emitting delta events."
- Check: concatenated streamed arguments equal non-streaming arguments, per parser, per surface.

### D6. vllm#38603 — Streaming last chunk contains non-empty tool_calls with empty `type`, causing client type validation error
- State: open, 2026-03-31. Linked PRs #38609, #38640, #39598 all CLOSED unmerged. Thread only partly read. **Low confidence on root cause.**
- Components: final SSE chunk serialization x strict client validation (`AI_TypeValidationError`, apparently the Vercel AI SDK).
- Trigger: streaming tool calls; the chunk carrying `finish_reason: "tool_calls"`.
- Symptom: client-side CRASH (schema validation).
- Root cause: a maintainer acknowledges a bug in the `type` field of the last chunk. The pasted chunk also carries non-vLLM-looking usage fields (for example `"credit":0.45`), so a gateway may sit in the path and have filled the empty strings. I could not separate the two.
- Quote: "this is indeed a bug when setting the type field for the last streaming chunk."
- Check: validate every chunk against the SDK schema (`type` must be `"function"` when present).

### D7. vllm#47903 — A tool call truncated by `max_tokens` diverges between streaming and non-streaming
- State: open, 2026-07-07. Related: #65693 (same class on `/v1/messages`, see "Also read").
- Components: finish_reason logic x tool-parser, with two separate serving paths.
- Trigger: `max_tokens` (or a stop) cuts generation inside a tool call. Single turn.
- Symptom: SILENT divergence: non-streaming returns `finish_reason=length`, no tool calls, raw `<tool_call>` markup in content; streaming returns `finish_reason=tool_calls` with arguments `'{"query'`.
- Root cause (comment, backed by a GPU-free unit test): the streaming path forces `tool_calls` whenever any tool delta was sent; the non-streaming path gates on `finish_reason == "stop"`.
- Quote: "overrides `finish_reason` to `"tool_calls"` whenever any tool-call delta was streamed, even when generation actually finished with `"length"`."
- Check: stream vs non-stream differential on truncated generations; "finish_reason=tool_calls implies arguments parse as JSON".

### D8. vllm#58824 — llama3_json streaming drops assistant content that starts with `{` but is not a tool call
- State: open, 2026-09-26. Linked PRs #58829, #67667 OPEN.
- Components: streaming tool-parser.
- Trigger: streaming; a plain answer starting with `{` (a JSON answer). Also: a call with empty arguments gives `''` when streamed vs `'{}'` otherwise.
- Symptom: SILENT (answer disappears: `content=None`, no tool calls).
- Root cause (issue body): the streaming parser commits to "tool call" from the first character and never falls back.
- Quote: "decides between content and tool call from the first character only"
- Check: stream vs non-stream differential; conservation invariant (every generated character lands in content, reasoning or a tool call). Found by an offline parser-conformance suite named in the issue.

---

## E. Reasoning x tool calls x structured output / tool_choice

### E1. vllm#39056 — tool calls lost when XML `<tool_call>` is emitted inside `<think>`
- State: open, 2026-04-06. Linked PRs #44141 CLOSED, #55759 OPEN. 25 comments, partly read.
- Components: reasoning-parser x tool-parser pipeline. Clients mentioned: OpenCode, Claude Code.
- Trigger: the model emits the tool call before closing `</think>`. Non-streaming confirmed; commenters report it with other models using the same parser.
- Symptom: SILENT (populated `reasoning`, empty `tool_calls`); "this stops agent loop in random moments".
- Root cause (issue body): everything before `</think>` goes to reasoning, and the tool parser inspects only what is left.
- Quote: "downstream tool parsing only inspects `content`."
- Check: invariant "tool-call start token present in output token ids implies a tool call or an explicit error". Note the opposite failure in E5.

### E2. vllm#19051 — 400 response when using Qwen3 + reasoning + tool calling + `tool_choice` "required"
- State: closed (completed) by PR #19075 (MERGED), 2025-06-03.
- Components: reasoning-parser x `tool_choice=required` parsing path.
- Trigger: thinking on and `tool_choice: "required"`. Single turn.
- Symptom: 4xx (a Pydantic JSON error surfaced to the client; the input value begins with `<think>`).
- Root cause (error text + fix title): the required path parsed the raw output as a JSON list of calls without stripping reasoning first.
- Quote: "when I make a request with `"tool_choice": "required"`, it seems to conflict with the reasoning parsing."
- Check: feature-interaction matrix (reasoning on/off x tool_choice auto/required/named x stream on/off).

### E3. vllm#40528 — Forced `tool_choice` crashes with AssertionError when the reasoning parser consumes all content
- State: open, 2026-04-21. Linked PR #40529 CLOSED unmerged; overlapping PR #40148 mentioned [not opened].
- Components: reasoning-parser x named tool_choice path.
- Trigger: named tool_choice; the model's whole output lands in reasoning so `content` is None.
- Symptom: CRASH (`assert content is not None`; reporter lists five assert sites in three files).
- Root cause (issue body): the same class as E2, fixed for `required` but not for the two named-function request shapes.
- Quote: "The `"required"` mode was partially fixed in a recent commit but the named function modes still crash."
- Check: the same interaction matrix; assert-free handling of an empty content channel.

### E4. vllm#51679 — qwen3_xml tool parser consumes `</think>`, merging reasoning into `content`
- State: open, 2026-08-10. Linked PR #51858 CLOSED unmerged. The body was edited by the reporter to retract one claim.
- Components: unified parser engine x configuration (tool parser set, no reasoning parser) x template that opens `<think>` in the generation prompt.
- Trigger: `--tool-call-parser qwen3_xml` with no `--reasoning-parser`.
- Symptom: SILENT (reasoning concatenated into `content`, with the only delimiter removed).
- Root cause (comment trace, static analysis only): the tool adapter always starts the shared engine in `CONTENT` state, and a content-state rule absorbs `</think>`; correct when a reasoning parser is attached, wrong otherwise.
- Quote: "the transition actually responsible is the `(CONTENT, THINK_END)` absorb rule, reached because the tool adapter always starts the engine in `CONTENT`."
- Check: conservation invariant across parser configurations (the parser may reclassify text but must not delete delimiters when nothing consumes them).

### E5. vllm#58147 — Qwen3 parser turns tool-call markup the model quotes into real tool calls
- State: open, 2026-09-22. Linked PR #59821 OPEN.
- Components: unified parser x model text that mentions the tool format.
- Trigger: the model quotes or explains tool-call syntax in reasoning or content (echoing the template's example block, showing the user an example). The reporter ran a 3,600-request A/B against an alternative chat template suggested in the thread; I did not read the result.
- Symptom: SILENT phantom tool calls: names not in `request.tools` (`function_name`, `...`) and duplicates of real ones.
- Root cause (issue body): engine transitions fire on marker text wherever it appears.
- Quote: "Both reach the client as ordinary `tool_calls`, so a harness executes them."
- Check: output invariant "every returned tool name is in `request.tools`".

### E6. vllm#64326 — `DelegatingParser.parse` ignores `model_output_token_ids`, so markers written as plain text become tool calls or end reasoning
- State: open, 2026-10-28. Linked PR #65303 OPEN; PR #50676 mentioned [not opened].
- Components: non-streaming parser path x tokenizer (special token vs the same string spelled with ordinary tokens).
- Trigger: non-streaming; the output or the user prompt contains `</think>` or `<tool_call>` as literal text. Affects every engine-based parser family per the reporter. A commenter finds that for qwen3 the streaming path also gets the tool-call case wrong.
- Symptom: SILENT (phantom tool call or premature end of reasoning).
- Root cause (issue body): the non-streaming path matches markers on decoded text; the streaming path feeds token ids to the same engine.
- Quote: "the same output parses differently depending on `stream`."
- Check: stream vs non-stream differential with marker strings injected as text. The reporter says it was first filed privately and classified as a correctness bug, not a security issue.

### E7. vllm#39130 — `--reasoning-parser gemma4` silently disables structured output when `enable_thinking=false`
- State: closed (completed) by PR #45553 (MERGED), 2026-04-06.
- Components: reasoning-parser x structured-output engine x chat-template variant.
- Trigger: reasoning parser configured, thinking disabled, and a model variant whose template does not insert an empty thinking block (the small E4B model; not the 26B, per a contributor and the reporter).
- Symptom: SILENT (grammar never enforced; no warning). It was noticed only because constrained decoding was suspiciously fast.
- Root cause (issue body): `is_reasoning_end()` scans the prompt for think tokens and returns False when there are none; the structured-output engine waits for reasoning to end before applying the grammar, so it never starts.
- Quote: "There are no warnings or errors logged."
- Check: adversarial schema test (a schema the model would not satisfy unprompted, then validate the output) under each reasoning setting.

---

## Also read, not given a full record

- vllm#13978 (2025-02, closed not planned): Llama 3.x tool template asserts `tool_calls|length == 1`, so an assistant message with `tool_calls: []` in history gives a 500. Same class as A3.
- vllm#33916 (2026-02, closed by PR #41730): `IndexError` on `streamed_args_for_tool[index]` with the mistral parser while streaming; a commenter isolates `--stream-interval` as the trigger, a maintainer could not reproduce that. Same class as D1/D3.
- vllm#38158 (PR, MERGED 2026-03-30): with `n > 1`, streaming tool calls were corrupted because "token history and parser state are inadvertently shared across choices".
- vllm#19650 (2025-06, closed by PR #19662): switching the SSE dump from `exclude_unset` to `exclude_none` removed `"finish_reason": null` from chunks; raw-HTTP clients broke, the OpenAI Python SDK did not notice. Mirror image of C7.
- vllm#59834 (2026-10, closed; maintainers cite PRs #59307 [title+state only: MERGED] and #59859 [not opened]): Responses streaming regenerated item `id`/`call_id` in `response.completed`, so strict clients saw an identity change.
- vllm#65693 (2026-11, open; PR #65695 OPEN): `/v1/messages` streaming reports a tool call cut by EOS as `stop_reason: "tool_use"`; seen in a Claude Code session with a 44,271-character Bash command. D7 propagated through the Anthropic adapter.
- vllm#46737 (2026-06, closed by PR #47024): Codex Desktop sends `type: "namespace"` tools; vLLM returned a flattened name and Codex answered "unsupported call". HTTP 200 throughout.
- vllm#62830 (2026-10, open): `/v1/messages` ignores assistant prefill (final assistant turn is closed and a new one opened).
- vllm#67108 (PR, DRAFT, 2026-11): tool results arriving in B/A order for calls made in A/B order get mis-associated by templates that omit call IDs; a commenter adds that it also pairs images with the wrong tool result.
- vllm#35667 (PR, OPEN, 2026-03): Anthropic endpoint's fallback tool-call ID was `call_{int(time.time())}`, so calls within one second collide.
- vllm#39108 (2026-04, closed not planned): tool schemas using `$ref`/`anyOf` are passed to templates without dereferencing, so most models never see those properties.
- vllm#18412 (2025-05, closed not planned): `tool_calls.id` reported missing in streamed chunks; a commenter's test shows the id present in the first chunk, so likely a misreading.
- vllm#28266 (2025-11, closed): `max_completion_tokens` counts reasoning tokens, unlike the reference API as the reporter understands it.
- vllm#44793 (2026-06, closed not planned): claimed server-wide hang after one template `ValueError`; the reporter could not reproduce it in isolation. Not evidence.
- vllm#51651 (2026-08, open, no comments): reasoning missing on some turns of a tool loop; no diagnosis.
- PRs opened and read (description and first comments): #31778, #32768, #66383, #56315, #54964, #30437, #42683, #38158, #35667, #67108, #17644, #10979, #39630.
- PRs where only title and state were checked: #25355, #42664, #42691, #59307, #39626.

---

## Patterns

Counts are over the 45 full records unless a brief-list item is named. One issue can support several patterns. These are my observations; the sample was chosen by title relevance and comment count, so the proportions are not a prevalence estimate.

### P1. History re-rendering is not a round trip (11 records + 1 brief)
A1, A2, A3, A4, A5, A6, A7, A14, B4, C1, C6, plus brief #13978.
The server's own turn-1 output, or the legal way a client echoes it, is not accepted or not faithfully rendered on turn 2. The mismatch sits in small normalization gaps: `None` vs `""`, string vs list content, `arguments` as string vs dict vs string-of-string, tool-call ID format, empty assistant messages. Turn 1 always works. This is the most clearly agentic-specific class: none of these can fire without a tool call in history.

### P2. Poison-pill history: one bad turn breaks the conversation permanently (8 records)
A3, A8 (disputed), B2, B3, B4, C1, C6, and A1 in cumulative form.
Because the client resends the whole history, an error tied to one item recurs on every later request. Retrying does not help and the agent session is lost. B4 is the sharpest case: the server emits a malformed `arguments` string and then refuses its own output as input.

### P3. Silent prompt corruption that shows up only as quality loss (14 records)
A1, A2, A7, A8, A9, A10, A16, B1, B5, C3, C5, C8, E7, and A6.
No error on either side. The model sees a subtly wrong prompt (missing tool result, missing prior reasoning, stray tokens, turns split or reordered) and the symptom is "the model ignores the tool result", "the agent stops calling tools 3 times out of 10" (C8), or a repetition loop after 8-20 turns (A1). Reporters who found the cause did it by diffing `/tokenize` output (A2, A16) or planting a canary in history (A9). Several were found only through a side effect: E7 by a throughput anomaly, A16 by a token count.

### P4. Parser state inferred from the prompt, which breaks once the prompt contains history (5 records)
A11, A12, A13, E4, E7.
Reasoning parsers decide the initial state (inside or outside thinking) by scanning prompt token ids or assuming a template convention. Prior assistant turns re-rendered with their own `</think>`, a template variant that omits an empty thinking block, or a turn that starts with a tool call all invalidate the guess. Multi-turn specific in A11 and A12 ("does NOT happen on the first turn"); template-variant specific in A12 and E7 (same parser, two model sizes, different behaviour).

### P5. "One delta = one token" is assumed but false under load, speculative decoding and stream intervals (6 records + 1 brief)
D1, D2, D3, D4, D5, B6, brief #33916.
Streaming parsers are incremental state machines written against single-token deltas. Multi-token deltas come from `--stream-interval`, from multi-token/speculative decoding, and from the engine coalescing outputs when the API process falls behind (maintainer comment in D1). The last source makes these bugs load-dependent: D3 never reproduced single-stream and failed 5-30% under 6-14 concurrent agent streams; D2's repro needs concurrent clients. An agent swarm is exactly the workload that triggers them, and single-request tests pass.

### P6. Streaming and non-streaming are two implementations that disagree (12 records)
A5, A11, A12, A13, C7, D1, D2, D3, D4, D7, D8, E6.
A plain differential (same request, `stream` true vs false, compare content, reasoning, tool calls and finish_reason) is the single most productive oracle in this sample. It needs care on non-deterministic outputs, but several reports isolate it with a mock engine or at parser level with no model at all (D7, D8, E6, A14). A5 shows a second-order effect: the divergence (ID format) is harmless on turn 1 and crashes turn 2.

### P7. Reasoning, tool-call and tool_choice handling are composed by sequential passes and per-branch code (9 records)
A12, D4, E1, E2, E3, E4, E5, E6, E7.
Reasoning is split first and the tool parser sees the remainder; each `tool_choice` mode and each of stream/non-stream has its own branch. Results: tool calls inside thinking are lost (E1), reasoning inside required/named calls crashes (E2, E3), one parser's result overwrites the other's (D4), and a branch forgets the reasoning pass (A12). E1 and E5 pull in opposite directions (recover calls inside thinking vs never treat quoted markup as a call), so a fix for one risks the other.

### P8. Translation layers between API surfaces lose semantics and trail the clients (13 records)
Anthropic: C1, C2, C3, C4, C5, C6, C7, C8. Responses: B1, B2, B3, B5, B6. Plus brief #46737, #62830, #65693.
The Anthropic and Responses endpoints are converters onto the chat-completions path. Each conversion decision (where an inline system message goes, whether same-role turns merge, which content-block types exist, which object shape a tool has) can change the prompt. Triggers are often a client release: Claude Code >= 2.1.154 (C2), >= 2.1.207 (C3), tool search (C4, C6), Codex history shape (B2, B3). C2 to C3 is a chain: the 400 was fixed by accepting the role, which converted a loud failure into silent mis-rendering.

### P9. Strictness mismatches in both directions (6 records + 2 brief)
Server stricter than the reference API on input: B2, B3, C2, C4. Client stricter than the server's output: C7, D6, brief #19650, #59834.
Both come from serializing or validating with SDK types plus Pydantic options (`exclude_unset` vs `exclude_none`, required `id`/`status`). The OpenAI Python SDK masks output-side defects by filling defaults (#19650), so tests written with it pass while raw-HTTP or other-language clients break.

### P10. Markers as text vs markers as tokens: phantom or lost tool calls (3 records)
E1, E5, E6.
Parsers match decoded strings, so a model that talks about tool syntax, or a user prompt containing `</think>`, changes the parse. E5 delivers tool names that were never offered and the harness executes them. Coding agents are a natural trigger since their context often contains tool-call markup (documentation, logs, their own transcripts). I did not see this class discussed for multi-turn histories specifically.

### P11. Truncated tool calls are reported as complete (2 records + 1 brief)
D7, B4 (possibly), brief #65693.
When `max_tokens`, EOS or a stop token lands inside a tool call, some paths still say `finish_reason=tool_calls` / `stop_reason=tool_use`, with partial JSON or with `{}`. The agent is told to run a call it cannot parse, or a call with silently missing arguments, and may store it in history (linking to P2).

### P12. Incomplete fixes and fix-induced bugs (5 chains)
- A4 fixed for the template; the same failure returns through the Anthropic adapter (C1).
- E2 fixed for `required`; named tool_choice still asserts (E3).
- A10 restored the old field name on output; input was missed (A9), and the multi-turn test could not see it because it round-trips the server's own objects.
- A guard that coerces non-dict arguments to `{}` turned a parser quirk into silent argument loss (A7).
- C2's acceptance of inline system roles produced C3.

### Things I found surprising
- **A tool loop broken by the `model` field** (C5): alias canonicalization in the response, unrelated to parsing or templates, makes the client delete thinking blocks from its next request. The failure is a client-side heuristic reacting to an innocuous server choice that is documented behaviour.
- **Tests round-trip the wrong object** (A9): the multi-turn test feeds back `message.model_dump()`, not what a third-party SDK serializes. Several other bugs here would also survive such a test (A1 and A3 depend on how the client echoes null content or empty arguments).
- **Reporters often misdiagnose, and synthetic repros can confirm the wrong bug** (C4, B4, A8, E4, #44793, #18412). C4 was settled only by capturing the real request through a proxy. For a bug study this means issue-body root causes need a second source; I marked the ones that have none.
- **Template variants within one model family behave differently** (A12, E7): the same parser is right for one model size and wrong for another because the chat templates differ in whether they pre-insert a thinking block.
- **Other people are already building automated checkers in this space and filing from them.** D8 credits an offline tool-call-parser conformance suite ("canitoolcall"); the reporter of D7 says they built a fuzzer that found tool-calling issues across SGLang and vLLM; a third party is soliciting failing traces in D3 and B4 for a tool-calling debugger ("Toolcall Doctor"). Relevant as related or concurrent work. From what I saw these target single-request parser conformance and stream/non-stream divergence, not multi-turn history (P1-P4), but I only saw them through issue comments and did not inspect the tools.

### Which simple oracles would have caught what (my estimate, not tested)
- Stream vs non-stream differential, with random re-chunking of deltas: P5 and P6 records, about 14 of 45.
- Prompt containment / round trip (every tool result, prior argument set and prior reasoning in the request appears in the detokenized prompt; template-rendered call parses back with the paired parser): A1, A2, A6, A7, A9, A10, A14, B1, about 8.
- History well-formedness fuzzing over legal-but-unusual shapes (null content, `"null"` arguments, empty `tool_calls`, consecutive same-role turns, orphan results, list vs string content): A1, A3, A4, A15, C1, C8, B3, about 7.
- Wire-schema validation of every response/SSE event against official SDK types, and replay of recorded real-client traffic for request acceptance: B2, B3, C2, C4, C6, C7, D6, about 7.
- Output invariants (tool name in `request.tools`; `arguments` is JSON when finish_reason says complete; no reasoning markers in content; response `model` echoes request): B4, B5, C5, D7, E1, E5, about 6.
- No obvious cheap oracle: A8, C3 and A16's behavioural effect, and E7 (needs an adversarial schema). These need a model in the loop or a metamorphic prompt-equality test.
