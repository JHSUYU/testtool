# Agent-framework x serving-frontend bugs: non-vLLM frontends and model formats

Slice: llama.cpp server, Ollama, SGLang, TGI, LM Studio, mlx-lm, plus model-format issues (Harmony/gpt-oss, Kimi K2, Qwen/DeepSeek reasoning, Gemma, Mistral IDs).
Collected 2026-11-22. Out of scope and excluded: KV cache internals, scheduler, GPU/OOM, quantization, kernels.

## Method and honesty notes

- Every record below was opened and read by fetching the github.com / huggingface.co page and extracting the embedded issue JSON (body + comments). 79 pages were opened in total; 45 became full records, the rest are listed one line each in "Also read".
- Reading depth: issue body (first ~1.5-2.5k chars, more where needed) plus the first 4-6 comments; for a handful of long threads I pulled specific later comments in full. I did not read every comment of every long thread, so a later resolution may be missing.
- Quotes are verbatim from the page text. `[not opened]` marks an issue/PR number that I only saw referenced (in GitHub's "closed by" metadata or in a comment) and did not read. Root causes labelled "reporter's analysis" or "commenter's hypothesis" were not confirmed by a maintainer in what I read.
- Several 2026 reports are visibly LLM-assisted write-ups (very structured, sometimes self-corrected later in the thread). I kept only those where a maintainer response, a fix PR, or an independent reproduction backs the claim, and I say so when the thread walked a claim back.
- "State" is GitHub's state at fetch time. llama.cpp auto-closes stale issues as NOT_PLANNED; that is not a statement that the bug was invalid.

Symptom classes used: CRASH/5xx, 4xx, HANG/LOOP, SILENT (dropped or wrong content, malformed tool call, model sees a different prompt than the client sent), QUALITY.

---

## A. llama.cpp server (ggml-org/llama.cpp)

### A1. llama.cpp#19391 — ensure_ascii=true in consume_json_with_dumped_args causes garbled CJK tool call arguments in multi-turn conversations
- https://github.com/ggml-org/llama.cpp/issues/19391 — closed (stale, NOT_PLANNED), 2026-02-06. Reporter verified it is gone on the autoparser branch (#18675 `[not opened]`).
- Components: tool-call parser (partial-JSON re-serialization) x chat template (history re-render).
- Trigger: multi-turn required; history must contain a previous tool call whose arguments had non-ASCII text. Small model (Qwen3-1.7B). Not streaming-specific.
- Symptom: SILENT. Turn 1 tool args correct; turn 2 args are wrong characters (asked for 医院, got `带营` = 带营).
- Root cause: the parser re-dumps arguments with `ensure_ascii=true`, so the API returns `\uXXXX` escapes; the client echoes them, the template renders them literally, and the model imitates the escape style but cannot compute codepoints. Maintainer: the partial-JSON parse-and-reserialize design cannot preserve the model's original bytes in either direction.
- Quote: "Small models then **mimic this escape format** for their own output but fail to produce correct Unicode codepoints"
- Check: round-trip property — bytes of `arguments` returned by the API, re-rendered through the template, must equal the bytes the model emitted. Unicode args in a 2-turn test.

### A2. llama.cpp#17702 — gpt-oss-20b: Message has tool role, but there was no previous assistant message with a tool call!
- https://github.com/ggml-org/llama.cpp/issues/17702 — closed, 2025-12-02.
- Components: agent history management (Codex CLI 0.63, `wire_api = 'chat'`) x gpt-oss Jinja template `raise_exception`.
- Trigger: multi-turn, long agent run; history contains a `tool` message whose originating assistant tool_call is gone (maintainer suspects client-side compaction). Agent-specific.
- Symptom: CRASH/5xx, and persistent: "The agent runs for a while until it hits this issue at which point the server continuously responds with HTTP 500".
- Root cause: template enforces tool-call/tool-result pairing and throws; the harness produced an orphan tool result. Classified as a client bug. Because the full history is replayed, every retry fails identically.
- Quote: "Why would a tool response be sent without a tool call? Is codex performing some sort of compaction underneath?"
- Check: history well-formedness lint on the request (every `tool` message has a preceding assistant `tool_calls` entry) before rendering; return 400 with the offending index instead of a template 500.

### A3. llama.cpp#15755 — Server sends assistant message with content=null after tool call, causing runtime error
- https://github.com/ggml-org/llama.cpp/issues/15755 — closed (stale), 2025-09-02; still being reproduced 2025-12.
- Components: OpenAI message schema (`content: null`) x server message parser; later traced to generic tool-call parser x model output.
- Trigger: multi-turn; history contains assistant message with `tool_calls` and `content: null` (what the server itself returned). Seen via LangChain / n8n. Models without a native tool format (Qwen3-Coder, phi-4, Qwen3-VL).
- Symptom: CRASH — original report shows process abort (`terminate called ... Aborted (core dumped)`); a later reproducer gets `{"error":{"code":500,"message":"Content path must be a string"...}}` on about half of identical requests.
- Root cause: not confirmed by a maintainer. Reporter: re-parsing its own `content: null` output throws. Later commenter traced the 500 to `common/chat-parser.cpp`: the generic-format parser throws when the model emits `{"response":{...}}` instead of the `{"tool_call":{...}}` wrapper.
- Quote: "what(): Content path must be a string"
- Check: self-consistency — feed the server's own response message back as history (echo test). Also: parser must not throw on any model output.

### A4. llama.cpp#20861 — Qwen3.5 with Opencode: Assistant response prefill is incompatible with enable_thinking
- https://github.com/ggml-org/llama.cpp/issues/20861 — closed (NOT_PLANNED), 2026-03-22; reproduced by others through 2026-04 on Qwen3.6.
- Components: server "trailing assistant message = prefill" heuristic x thinking template x agent client (OpenCode).
- Trigger: multi-turn; the request's last message is an assistant message (client re-sends an incomplete assistant turn). Intermittent.
- Symptom: 4xx (`400 ... "Assistant response prefill is incompatible with enable_thinking."`), aborts the agent turn.
- Root cause (commenter, plausible, not maintainer-confirmed): the server infers continuation mode from message order; thinking templates cannot be prefilled. Workaround `--no-prefill-assistant`. Same heuristic as A14.
- Quote: "It sent incomplete assistant message back again and expect AI could continue to generate the rest of response."
- Check: history-shape fuzzing (trailing assistant, with/without tool_calls, with/without thinking) — expected a defined behaviour for each shape.

### A5. llama.cpp#30357 — reasoning/content whitespace is not round-trippable for Qwen3.5+ chat templates -> prefix-cache invalidation
- https://github.com/ggml-org/llama.cpp/issues/30357 — open, 2026-10-11.
- Components: PEG output parser (whitespace stripping at `<think>` / `</think>` / `<tool_call>` boundaries) x chat template re-render x slot prompt cache.
- Trigger: multi-turn with `reasoning_content` echoed verbatim by the client; model emits non-canonical whitespace at a boundary, or generation ends inside a whitespace run (reachable via `max_tokens`).
- Symptom: SILENT prompt drift (re-rendered history differs from the tokens the model actually produced), visible as full re-prefill; maintainer also notes it "could result in in-context learning if the trailing whitespace is not stripped".
- Root cause: parse strips/keeps whitespace in ways the template cannot invert, so `render(parse(output)) != output`.
- Quote: "a perfectly-behaved client that echoes exactly what the API returned will, by construction, mismatch what the server cached"
- Check: token-level round-trip — tokens of the re-rendered assistant turn must be a prefix-match of generation-prompt + generated tokens. Cheap proxy: cache-hit length after an echo turn.

### A6. llama.cpp#27367 — HTTP 500 when a system message appears mid-conversation (strict chat templates, e.g. Qwen3.x)
- https://github.com/ggml-org/llama.cpp/issues/27367 — closed (stale, NOT_PLANNED), 2026-08-19.
- Components: agent harness message roles (Claude Code hook/reminder injection, Codex `developer` role) x model template `raise_exception('System message must be at the beginning')`.
- Trigger: multi-turn; a `system` (or `developer`, mapped to system) message after position 0. Both `/v1/chat/completions` and `/v1/messages`. Plain chat never hits it.
- Symptom: CRASH/5xx on every agent request.
- Root cause: constraint lives in the model vendor's template; server applies it to an unmodified message list. Maintainers: not llama.cpp's issue. Compare C11, where Ollama resolves the same constraint by silently reordering.
- Quote: "Agents inject system/developer messages mid-conversation, the server maps `developer` to `system`, and the template then kills every agent request with a 500."
- Check: render a corpus of real agent transcripts (Claude Code, Codex, OpenCode shapes) through each template in CI; none may raise.

### A7. llama.cpp#25321 — gpt-oss/harmony: non-streaming final without channel markup hard-throws 500
- https://github.com/ggml-org/llama.cpp/issues/25321 — closed (stale), 2026-07-05. Maintainer acknowledged a real bug for the cookbook-style prompt.
- Components: Harmony PEG grammar x non-streaming vs streaming parse path.
- Trigger: gpt-oss, structured-output style prompt, non-streaming; model emits a bare final (or `<|constrain|>` tags) without `<|channel|>...<|message|>`.
- Symptom: CRASH/5xx ("does not match the expected peg-native format") non-streaming; streaming path degrades leniently.
- Root cause: every grammar branch requires channel markup; the lenient partial-AST fallback is only reachable when `is_partial=true`, which the non-streaming path never sets.
- Quote: "The 500 when using the prompt and not response_format is a legitimate bug." / "I rather have the blocking API mirror the streaming API."
- Check: stream vs non-stream differential on identical seed.

### A8. llama.cpp#20359 (fix PR #20385) — tool call arguments contain invalid JSON (mixed single/double quotes) with large payloads
- https://github.com/ggml-org/llama.cpp/issues/20359 and https://github.com/ggml-org/llama.cpp/pull/20385 — closed/merged 2026-03-11. Regression bisected by reporter to commit c96f608.
- Components: tool schema -> grammar generator (JSON key order) x model's learned argument order.
- Trigger: single turn, but needs an agent-sized request: ~5000+ char system prompt and 20+ tools (Home Assistant). Minimal requests pass. Streaming and non-streaming both.
- Symptom: SILENT. `{"name": "Front Door Lock', 'domain': 'lock"}` — syntactically valid JSON with the second parameter stuffed inside the first string.
- Root cause: `nlohmann::json` sorted properties, so the grammar forced a different parameter order than the schema shown in the prompt; the model "escaped" through the only free region (a string value).
- Quote (PR): "This confuses the model, as it attempts to emit parameters in the same order as the JSON schema but is grammar constrained from doing so."
- Check: schema validation alone would NOT catch it (output conforms if `domain` is optional). Catches it: property-order preservation test in the grammar generator; differential constrained vs unconstrained output.

### A9. llama.cpp#21660 — Incomplete UTF-16 surrogate in tool call arguments causes 500 (b8701) or segfault (b8702+)
- https://github.com/ggml-org/llama.cpp/issues/21660 — closed, 2026-04-09 (maintainer pointed to commit 0ec191e; reporter re-verified with Gemma 4 only).
- Components: tool-call argument JSON parser x model output containing `\ud83d` without the low surrogate.
- Trigger: emoji in the system prompt / history (OpenClaw IDENTITY.md) that the model copies into tool args. Workaround listed: "Start a new conversation (clear history containing emoji)".
- Symptom: CRASH — 500 on one build, server segfault on the next.
- Root cause: partial-JSON handling of escaped surrogate pairs; an unpaired high surrogate reaches the JSON parser.
- Quote: "surrogate U+D800..U+DBFF must be followed by U+DC00..U+DFFF"
- Check: parser fuzzing with astral-plane characters in both raw and `\u`-escaped form, split at every byte boundary.

### A10. llama.cpp#24863 (related #24658) — peg-native: `Until(...)` GBNF generation grammar and PEG parser disagree on the value/terminator boundary
- https://github.com/ggml-org/llama.cpp/issues/24863 — closed 2026-06-21 (closing PRs #24869, #25975 `[not opened]`). Related https://github.com/ggml-org/llama.cpp/issues/24658 (closed stale, 2026-06-15).
- Components: auto-generated GBNF sampling grammar x auto-generated PEG parser (both derived from the template).
- Trigger: agentic streaming tool calls with Qwen3.6 XML dialect; model emits a duplicate `</parameter>`. In #24658: ~22 tools and multiple calls in one response; a commenter reports it "happens every time multiple tool calls are performed, regardless of model" after commit 0ae3f450f.
- Symptom: CRASH of the stream (#24863); in #24658 the generated grammar fails its own `parse_grammar`, generation runs unconstrained, and raw tool-call tokens leak to the client (SILENT).
- Root cause: the grammar over-approximates the parser. Maintainer adds that strict required-argument ordering makes the model fight the grammar.
- Quote: "The grammar is not under-applied — it actively **permits** the malformed output, while the parser rejects it."
- Check: "parser cannot parse what the grammar permits" — sample strings from the generated GBNF and feed them to the generated parser (the reporter attached exactly such a test). Also: generated grammar must compile for N tools, N in {1, 5, 25, 50}.

### A11. llama.cpp#20260 — peg-native parser fails when model outputs text before `<tool_call>` (thinking model + tool calling)
- https://github.com/ggml-org/llama.cpp/issues/20260 — closed (NOT_PLANNED; "closed by" lists #22624 `[not opened]`), 2026-03-09, 34 comments.
- Components: lazy grammar trigger x reasoning-phase parser state.
- Trigger: multi-turn agent loop (GitHub Copilot Chat agent mode, many tools), Qwen3.5 with thinking; model writes a tool call while still inside `<think>`.
- Symptom: CRASH/5xx "Failed to parse input at pos N" mid-loop.
- Root cause (maintainer hypothesis, agreed by second maintainer): trigger and parser are independent; the grammar starts constraining to a tool call inside reasoning, so `</think>` can never be emitted.
- Quote: "The parser does not support tool calls in this context, while the lazy trigger begins constraining the output regardless, causing `</think>` to never be emitted and parsing to fail."
- Check: state-machine consistency — the set of states in which the grammar trigger can fire must equal the set in which the parser accepts a tool call.

### A12. llama.cpp#22684 — Qwen3.5 and 3.6 tool call emitted in reasoning_content instead of delta.tool_calls (GitHub Copilot client)
- https://github.com/ggml-org/llama.cpp/issues/22684 — closed (NOT_PLANNED; "closed by" lists #23773, #24202 `[not opened]`), 2026-05-04.
- Components: client reasoning handling x interleaved-thinking template x streaming parser.
- Trigger: multi-turn; history has assistant tool-call turns whose reasoning the client did not send back. Streaming.
- Symptom: SILENT. A complete `<tool_call>...</tool_call>` is streamed inside `delta.reasoning_content`, `finish_reason: "stop"`, no `tool_calls`; the agent just stops.
- Root cause: per maintainer, client omission of reasoning in history puts the model off-distribution so it calls tools inside the think block.
- Quote: "This is a client issue. The Qwen 3 series models use interleaved thinking, which requires reasoning traces to be passed back to the model when emitted in assistant tool-calling responses"
- Check: request lint — thinking model + assistant `tool_calls` in history without `reasoning_content` -> warn. Output lint — tool-call opener inside reasoning.

### A13. llama.cpp#23535 — whitespace is stripped from tool call parameters, producing incorrect results
- https://github.com/ggml-org/llama.cpp/issues/23535 — closed 2026-07-21 (fix PRs #23602, #24624 `[not opened]`), opened 2026-05-22.
- Components: PEG tool-call parser x XML-style parameter values x exact-match edit tools.
- Trigger: any coding agent with a find/replace tool; parameter value starts with indentation. Qwen3.6.
- Symptom: SILENT. `"    def foo():"` arrives as `"   def foo():"`; the edit tool's exact match fails and the agent retries.
- Root cause: parser unconditionally trims one leading/trailing whitespace character of every parameter.
- Quote: "A single leading/trailing whitespace character is unconditionally trimmed from tool call parameters."
- Check: parser round-trip with whitespace-significant values (leading spaces, trailing newline, tabs).

### A14. llama.cpp#27588 (fix PR #27626) — Trailing assistant message with tool_calls: calls silently dropped from rendered prompt
- https://github.com/ggml-org/llama.cpp/issues/27588 and https://github.com/ggml-org/llama.cpp/pull/27626 — fixed/merged 2026-08-25.
- Components: auto-continuation (prefill) heuristic x template render x autoparser continuation suffix.
- Trigger: request whose last message is an assistant message carrying `tool_calls` (agent replaying a history boundary). Reproducible with `/apply-template`, no inference.
- Symptom: SILENT. Assistant turn renders empty; the model continues from a prompt in which its pending tool calls do not exist.
- Root cause: three sites — heuristic fires on any trailing assistant message, final message popped from render list, continuation suffix skips `tool_calls`. Fix: skip auto-continuation when tool calls are present; explicit continuation now errors.
- Quote (PR): "--prefill-assistant + trailing assistant(tool_calls) = silent context corruption."
- Check: content conservation — every tool-call name/argument in the request messages must appear in the rendered prompt.

### A15. llama.cpp#22240 (fix PR #22827) — Tool call validation error with anyOf schema types (Claude Code built-in tool)
- https://github.com/ggml-org/llama.cpp/issues/22240 — closed 2026-05-08 by https://github.com/ggml-org/llama.cpp/pull/22827 ("common : do not wrap raw strings in schema parser for tagged parsers"; PR body has no explanation).
- Components: JSON-schema -> parser generator x tagged (XML) tool format x client-side schema validation.
- Trigger: tool parameter declared with `anyOf` (Claude Code `TaskUpdate.status`; also Zed, OpenClaw). Model-independent per reporter.
- Symptom: SILENT at the server, then client-side `InputValidationError`: value arrives double-quoted (`"mode":"\"edit\""`).
- Root cause (from PR title + symptom; diff not read): string values under non-plain-string schemas were wrapped in quotes a second time.
- Quote: "the tool call validation fails incorrectly for `anyOf` schema types"
- Check: validate parsed arguments against the declared schema server-side; run the tool schemas of popular agents as a conformance corpus.

---

## B. Ollama (ollama/ollama)

### B1. ollama#17274 (related #14958) — Tool-call output is silently discarded when the parse fails
- https://github.com/ollama/ollama/issues/17274 — open, 2026-07-20 ("closed by" lists #18461/#18467/#18476 `[not opened]`). Related https://github.com/ollama/ollama/issues/14958 (closed 2026-03-19).
- Components: tool-call parser (tool-name validation) x response assembly.
- Trigger: model emits a `<tool_call>` naming a tool that is not registered (here the tool's description instead of its name; in #14958 a kebab-case name from the system prompt vs PascalCase definitions). Single turn; `/v1/chat/completions`.
- Symptom: SILENT. 200, `content: ""`, no `tool_calls`, `finish_reason: "stop"`, `completion_tokens: 40`. The #14958 reporter misdiagnosed it as a system-prompt-size threshold.
- Root cause: once the parser sees the opening tag but never completes a valid call, the buffered text is dropped at end of stream. The reporter first claimed a valid call was dropped, then retracted after recovering the raw bytes with a patched build.
- Quote: "40 tokens of near-correct, obviously-diagnosable output are dropped and the caller is given an empty string."
- Check: token conservation invariant — `completion_tokens > 0` implies content, reasoning, or tool_calls is non-empty.

### B2. ollama#12203 (related #12064) — gpt-oss:120b - thinking being returned in tool calls
- https://github.com/ollama/ollama/issues/12203 — open, 2025-09-06; deterministic reproducer added 2026-07. Related https://github.com/ollama/ollama/issues/12064 (open, 2025-08-25, same reporter).
- Components: client history (thinking not echoed) x Harmony renderer/parser.
- Trigger: multi-turn agent loop with tools; assistant turns in history lack the `thinking` field. Large `write_file` arguments make it worse.
- Symptom: CRASH/5xx `error parsing tool call` with reasoning prose concatenated onto the arguments; after retries the model returns nothing. In #12064 the raw args end `"], "path":...` (invalid JSON).
- Root cause: per maintainer, gpt-oss requires its analysis channel in history; without it the model's channel structure degrades. The residual malformed-JSON case is unexplained (maintainer guess: "the context shifts or the cache is busted").
- Quote: "it's absolutely a requirement for you to pass it back. the model behaves inconsistently without thinking for tool calls."
- Check: request lint for missing reasoning on tool-call turns; parser should return the raw text plus an error rather than 500.

### B3. ollama#17617 — model-leaked literal </think> in assistant history locks agentic clients into a self-sustaining tool-call loop (193 identical calls, ~31M tokens)
- https://github.com/ollama/ollama/issues/17617 — open, 2026-08-08. Cloud model `deepseek-v4-flash:cloud` via Anthropic-compat endpoint, Claude Code client.
- Components: reasoning delimiter handling in history rendering x agent replay.
- Trigger: long context (~162k tokens) where output starts degrading; one assistant text block contains a literal `</think>`; the client faithfully replays it every turn.
- Symptom: HANG/LOOP. 193 consecutive near-identical responses with the same Bash tool call until a human interrupted.
- Root cause (reporter's analysis, consistent with B4; maintainer attributes it to the cloud service, not the local renderer): the literal tag in assistant content is re-interpreted as a structural delimiter on every re-render, so each turn sees the same corrupted prompt.
- Quote: "193 consecutive responses, each containing near-identical garbage text plus the exact same tool call"
- Check: special-token literals in assistant/user/tool content must survive rendering as text; loop detector on identical consecutive tool calls is a harness-side mitigation.

### B4. ollama#17248 (PR #17263 open) — Cloud API corrupts literal </think> in user messages across thinking models
- https://github.com/ollama/ollama/issues/17248 — open, 2026-07-18; https://github.com/ollama/ollama/pull/17263 open.
- Components: vendor Jinja template (`content.split('</think>')` applied regardless of role) x prompt processing.
- Trigger: any message whose content contains the string `</think>` (code, docs, tool output about LLMs). deepseek-v4-flash, glm-5.2; native and OpenAI-compat endpoints.
- Symptom: SILENT. Text after the tag is dropped or the prompt structure changes; glm-5.2 "received only `hello `".
- Root cause: template splits every message on the closing tag; maintainer confirms and links the GLM template line. Proposed fix inserts a zero-width space into the tag in user messages.
- Quote: "The same request sent directly to the DeepSeek API preserves the literal text correctly"
- Check: echo test per role with each special-token literal; differential vs the vendor's own API.

### B5. ollama#12395 — Invalid tool usage: mismatch between tool calls and tool results (status code: 400)
- https://github.com/ollama/ollama/issues/12395 — open, 2025-09-24. Cloud models (gpt-oss:120b-cloud, qwen3-coder:480b-cloud, deepseek-v3.1).
- Components: agent history construction x server-side history validation (cloud only).
- Trigger: multi-turn; assistant `tool_calls` message not followed by a `tool` message, or the client never appended the assistant tool-call message, or a tool call in history refers to a tool absent from `tools` (sub-agent handoff). Clients: MCP client, n8n, opencode.
- Symptom: 4xx on every subsequent turn.
- Root cause: strict pairing check exists on the cloud path; the same malformed history is tolerated locally, so clients were developed against the lenient path.
- Quote: "This error message pops up when there isn't a subsequent message with role `tool` after a message with `tool_calls`."
- Check: history well-formedness lint client-side; differential local vs cloud on identical requests.

### B6. ollama#9802 — Messages[].ToolCalls not passed correctly to the template
- https://github.com/ollama/ollama/issues/9802 — open, 2025-03-17.
- Components: OpenAI-compat endpoint message conversion x Go template `.ToolCalls`.
- Trigger: multi-turn; assistant message with `tool_calls` in history, sent to `/v1/chat/completions`, custom template (Gemma3 with tools).
- Symptom: SILENT. The assistant turn renders as `<start_of_turn>model<end_of_turn>` (empty); the tool result then appears with no preceding call.
- Root cause: not confirmed. Maintainer reproduced that `/api/chat` renders correctly and `/v1` does not; `/api/chat` needs `arguments` as a map, OpenAI clients send a string.
- Quote: "Seems to be an issue with `/v1/chat/completion`, works as expected with `/api/chat`"
- Check: endpoint differential — the same logical conversation through `/v1` and `/api/chat` must render the same prompt.

### B7. ollama#14259 (related #8531) — Chat history and embedding truncation happens silently with no user-visible indication
- https://github.com/ollama/ollama/issues/14259 — open, 2026-02-14. Related https://github.com/ollama/ollama/issues/8531 (closed, 2025-01-22).
- Components: context-window truncation (`server/prompt.go`) x chat API response.
- Trigger: conversation tokens exceed `num_ctx`; inevitable in long agent sessions and with long tool outputs. `truncate` defaults to true.
- Symptom: SILENT. Oldest messages dropped; only a `slog.Debug` line. Commenter measurement: 160,689-token prompt, `num_ctx=32768`, HTTP 200, `prompt_eval_count: 16387`, model invents the fact that was at the head. In #8531 a single oversized user message is cut by the runner (`truncating input prompt limit=16000 prompt=30838 keep=4`) and the system prompt's instruction is lost.
- Root cause: by design; no `truncated` field in the response, and usage reports the post-truncation count.
- Quote: "Users sending messages via the API receive no indication that their conversation history was truncated"
- Check: head/tail canary strings; compare `prompt_eval_count` against a client-side token count of the request.

### B8. ollama#17427 — num_ctx prompt truncation limit is silently half the configured value (num_ctx/2 + 2)
- https://github.com/ollama/ollama/issues/17427 — closed, 2026-07-27; independently confirmed on another OS/model.
- Components: server-side message pruning x runner-side context shift.
- Trigger: a prompt longer than the context buffer (not merely close to it).
- Symptom: SILENT. Only `num_ctx/2 + 2` tokens are kept, far less than fitting requires.
- Root cause: maintainer explains two independent trimming stages — the server drops whole messages; anything still too long is cut by the runner to half the buffer to leave room for generation. Documented behaviour differs ("trimming to fit").
- Quote: "If the prompt is longer than the length of the context buffer, then only enough tokens to fill half of the buffer are used"
- Check: sweep prompt length across `num_ctx` and plot `prompt_eval_count`; the cliff at the boundary is visible immediately.

### B9. ollama#14570 (related #16383) — qwen3 tool call parser returns 500 when model output is truncated
- https://github.com/ollama/ollama/issues/14570 — open, 2026-03-03 (PR #14835 `[not opened]`, described by its author in-thread). Related https://github.com/ollama/ollama/issues/16383 (open, 2026-06-01).
- Components: output truncation (`num_predict` / context full) x per-model tool-call parser.
- Trigger: tool call with a large argument (writing a file through a tool) cut off mid-JSON; more likely late in a session when history has consumed the window. #16383: qwen3.6 intermittently emits a stray `</function_invocation>` wrapper.
- Symptom: CRASH/5xx after 1-3 minutes of generation; no `done_reason: "length"`. A later commenter on a newer version sees instead HTTP 200 with `done: false`, empty body.
- Root cause: parser returns a hard error on incomplete or drifted markup and the handler maps it to 500.
- Quote: `msg="qwen3 tool call parsing failed" error="failed to parse JSON: unexpected end of JSON input"`
- Check: truncate a valid tool-call output at every token position and require a well-formed response with a length finish reason.

### B10. ollama#18916 — Qwen3.5 4B returns thinking-only responses for a long conversation
- https://github.com/ollama/ollama/issues/18916 — open, 2026-10-10.
- Components: client not echoing reasoning x renderer writing an empty think block per assistant turn x forced-open `<think>` generation prompt.
- Trigger: multi-turn tool loop (Copilot, Codex, Claude Code via proxy, Open WebUI); earlier assistant turns have no `thinking`. Fails even on short 2-tool tasks (4 of 6 runs in one report).
- Symptom: SILENT. 200, `done_reason: "stop"`, only `message.thinking`; final answer sits inside the think block; Copilot shows "Sorry, no response was returned".
- Root cause: maintainer attributes it to the model (EOS without `</think>`, same under Jinja and MLX). Commenter's replay experiment points at history rendering: empty-final in 13/16 runs with empty think blocks rendered vs 0/16 with them omitted; restoring real reasoning also fixes it.
- Quote: "Every earlier assistant turn of the tool loop had been rendered as an empty `<think>\n\n</think>` block, because the client didn't send reasoning back"
- Check: template lint — never render an empty reasoning block for a turn of the current tool loop; output lint — empty content with non-empty reasoning and finish=stop.

### B11. ollama#19762 — Qwen 3.8 system messages moved to start because of template error
- https://github.com/ollama/ollama/issues/19762 — open, 2026-11-18.
- Components: Go renderer (`normalizeQwen38Messages`) x agent mid-conversation system messages x prefix cache.
- Trigger: multi-turn; a system message inserted after the conversation started.
- Symptom: SILENT reorder — the instruction is folded into the leading system turn, so the model sees it at a different position than the client sent, and the whole prefix changes.
- Root cause: added to avoid the "system message must be at the beginning" 500 (#17754 `[not opened]`); the maintainer says the renderer deliberately follows the vendor Jinja template's constraint.
- Quote: "Doing this ensures prefix cache is ineffective when inserting a system message, so it's definitely undesirable."
- Check: order conservation — relative order of message contents in the rendered prompt equals request order; prefix-stability test when appending messages.

### B12. ollama#11704 (fix PR #11759) — GPT-OSS 120B has malformed tool calls
- https://github.com/ollama/ollama/issues/11704 — closed 2025-08-06 by https://github.com/ollama/ollama/pull/11759.
- Components: OpenAI-compat conversion layer x Harmony format.
- Trigger: multi-turn agent run over `/v1/chat/completions` with gpt-oss; assistant messages that carry both content and tool calls.
- Symptom: SILENT. Tool call returned with `"name": "assistant<|channel|>analysis"` — a piece of Harmony header parsed as the function name.
- Root cause: the compat layer assumed content and tool calls are mutually exclusive (PR text; I did not read the diff, so which direction lost data is not verified).
- Quote (PR): "Previously our OpenAI chat completions compat layer assumed that tool calls and content would never be provided together, but this is not a correct assumption."
- Check: returned tool name must be a member of the request's `tools`; conversion round-trip for messages with content + tool_calls + reasoning.

---

## C. SGLang (sgl-project/sglang)

### C1. sglang#23363 — KimiK2Detector streaming parser silently drops / hangs on multi-turn tool calls with long arguments
- https://github.com/sgl-project/sglang/issues/23363 — closed 2026-09-15, opened 2026-04-21. Reporter landed the same fix in vLLM (vllm#37184 `[not opened]`).
- Components: streaming tool-call detector (regex + buffer) x Kimi K2 token format x agent clients (Cline, Roo, Claude Code).
- Trigger: streaming; multiple tool calls per turn; JSON args >5 KB with braces, markdown, emoji; marker split across chunks; closing marker never emitted because of `max_tokens`; detector instance reused across requests.
- Symptom: HANG (client stuck in `partial: true`), SILENT drop (only the first of N calls), tool tokens leaking into content/reasoning.
- Root cause (reporter's instrumentation, 7 defects; a later commenter confirms most were since reworked): lazy `\{.*?\}` regex stops at the first `}`; unbounded buffer; exception handler leaves poisoned state that leaks into the next request.
- Quote: "the detector instance is **reused between requests** and the previous failure leaks state"
- Check: re-chunking invariance (same text, any split points, same parsed result); stream vs non-stream differential; nested-brace arguments.

### C2. sglang#17551 — DeepSeek V3.2: All output marked as reasoning_content after tool call result
- https://github.com/sgl-project/sglang/issues/17551 — closed, 2026-01-22. Fix PR https://github.com/sgl-project/sglang/pull/17589 was closed unmerged; maintainers called the behaviour expected.
- Components: custom prompt encoder (`encoding_dsv32.py`) x reasoning parser `force_reasoning` x client history.
- Trigger: multi-turn; last message is a `tool` result; thinking enabled; client did not send `reasoning_content` for the tool-call turn.
- Symptom: SILENT. Final answer returned in `reasoning_content`, `content` empty. Workaround found by reporter: append a dummy user message.
- Root cause: the encoder appends `<think>` when a tool result is last, and the parser then treats everything as reasoning unless the model emits `</think>`; without prior reasoning in history the model does not.
- Quote: "When the `tool` message is the **last message** (i.e., `index >= last_user_idx`), the code adds `<think>` after the function results."
- Check: output lint (empty content + non-empty reasoning + stop); history lint for missing reasoning.

### C3. sglang#12932 (cause PR #12423) — Kimi-K2-Thinking drops optional tool call parameters after reasoning phase
- https://github.com/sgl-project/sglang/issues/12932 — closed, 2025-11-10, 31 comments (I read 8). https://github.com/sgl-project/sglang/pull/12423 merged 2025-11-01.
- Components: structured-output grammar for tool calls (`SGLANG_TOOL_STRICT_LEVEL`) x model.
- Trigger: tool with optional parameters; reasoning shows the model intends to pass one; strict level on.
- Symptom: SILENT. Optional argument missing from the call.
- Root cause: suspected by maintainers to be the tool-call grammar altering sampling; maintainer workaround is `SGLANG_TOOL_STRICT_LEVEL=0`. Not fully settled in the part I read. The strict level had been added ten days earlier to raise K2 Vendor Verifier scores (PR reports schema errors 179 -> 18 -> 6 across levels 0/1/2).
- Quote: "ebnf is grammar guided decoding, it will affect the sampling distribution."
- Check: differential constrained vs unconstrained on a set with optional params; consistency check between reasoning text and emitted arguments.

### C4. sglang#48791 — Reasoning parser splits on first occurrence of closing think tag
- https://github.com/sgl-project/sglang/issues/48791 — open, 2026-11-06 (PR #48916 `[not opened]`).
- Components: shared `BaseReasoningFormatDetector` (deepseek, qwen3, glm45 detectors inherit it).
- Trigger: the model quotes the literal closing tag inside its reasoning — agentic conversations about think-tag handling. Commenter measured live rates over 432 requests on two models.
- Symptom: SILENT. Reasoning truncated mid-token, rest of the chain of thought plus a dangling tag leaks into `content`. Streaming is worse per a commenter: "the model EOSes at the mis-split point, so `content` comes back empty and the turn ends silently."
- Root cause: string search for the first occurrence instead of matching the special token id.
- Quote: "both parse paths anchor on the **first** occurrence of `think_end_token`"
- Check: token-id-based delimiter matching; test prompts that force the tag to be quoted. Note the thread itself asks readers not to paste the raw tag into a model turn — bug reports about this bug re-trigger it in agents that read them.

### C5. sglang#43523 — DeepSeekV3Detector streaming drops the first tool call when two complete calls arrive in one increment
- https://github.com/sgl-project/sglang/issues/43523 — open, 2026-10-10 (three competing PRs, `[not opened]`).
- Components: streaming detector regex x chunk coalescing under backlog.
- Trigger: streaming + parallel tool calls + load (or a large `--stream-interval`): several queued chunks are joined into one increment.
- Symptom: SILENT. Only the second call is emitted, at `tool_index` 0.
- Root cause: greedy `(.*)<｜tool▁sep｜>` matches from the last separator.
- Quote: "Under a streaming backlog, `_coalesce_streaming_chunks` (...) joins every queued chunk into one increment, and so does a large `--stream-interval`."
- Check: re-chunking invariance (metamorphic): parse(whole) == parse(any partition).

### C6. sglang#29441 — Empty content chunk in SSE stream before tool call chunks breaks AI SDK providers
- https://github.com/sgl-project/sglang/issues/29441 — closed (inactivity; "closed by" lists #29539 `[not opened]`), 2026-06-26.
- Components: SSE chunk sequence x client stream state machine (Vercel AI SDK: OpenCode, Open WebUI).
- Trigger: streaming + tools, Qwen3.6 with reasoning and tool parsers.
- Symptom: SILENT at the client. A `{"delta":{"content":""}}` chunk precedes the tool-call chunks; the SDK treats it as a finished text turn.
- Root cause: server emits a spec-tolerated but unusual chunk; client interprets it strictly.
- Quote: "The client truncates the stream at that point, so tool calls are never delivered to the frontend."
- Check: differential of SSE chunk-shape sequences against the OpenAI reference; replay captured streams through popular client SDK parsers.

---

## D. Model-format boundary (vendor repos, HF template discussions, cross-provider)

### D1. MoonshotAI/Kimi-K2#128 — K2.6 emits empty <|im_end|> after </think> on multi-turn tool-call followups (OSS ~87% failure; hosted API works on the same context)
- https://github.com/MoonshotAI/Kimi-K2/issues/128 — open, 2026-05-20.
- Components: client-chosen `tool_call.id` x chat template (renders the id verbatim) x model training distribution x hosted gateway.
- Trigger: multi-turn; history has assistant `tool_calls` + `tool` results with OpenAI-style ids (`call_0001`). vLLM 0.21.0 and SGLang 0.5.11 both reproduce; streaming and non-streaming.
- Symptom: SILENT. Fluent reasoning naming the next tool, then EOS: empty content, zero tool calls, loop "completes". `finish_reason` is `"stop"` non-streaming but `"tool_calls"` streaming.
- Root cause (reporter's controlled experiment, consistent with D2's official text): the model was trained on ids of the form `functions.<name>:<idx>`. Same 21-message context: OpenAI-style ids 2/15 OK; canonical ids 20/20 OK.
- Quote: "The OSS↔hosted gap, the 87% multi-turn EOS rate, and the SGLang non-streaming `PARSER_FAIL` differential all collapse to a single client-side issue: `tool_call.id` format."
- Check: differential vs vendor API on multi-turn transcripts; metamorphic test — renaming opaque ids must not change behaviour.

### D2. MoonshotAI/K2-Vendor-Verifier README (and #11) — same weights, very different tool-call accuracy across vendors
- https://github.com/MoonshotAI/K2-Vendor-Verifier (README read 2026-11-22; results dated 2025-11-15) and https://github.com/MoonshotAI/K2-Vendor-Verifier/issues/11 (closed, 2025-10-11).
- Components: vendor serving stack (parser, guided decoding, id handling, template revision) x model.
- Trigger: 4,000 tool-call requests replayed against each provider and compared with the official API.
- Symptom: QUALITY/SILENT. K2-0905 schema accuracy: official 100%, vLLM 76.00%, SGLang 73.13%, several commercial vendors about 72%. K2-thinking: SGLang 95.52%, vLLM 87.22%.
- Root cause (vendor's own list): wrong engine/template versions; tool-call ids in history not in the trained format; no guided decoding.
- Quote: "Before invoking the K2 model, our official API automatically renames all tool call IDs to the format `functions.func_name:idx`, so this is not an issue for us."
- Check: this is the check — record/replay differential against a reference deployment with two metrics (`finish_reason` agreement F1, schema validity). Caveat from issue #17: published numbers and the public sample set had different sizes, confusing self-runs.

### D3. MoonshotAI/Kimi-K2#26 — kimi_k2 + SGLang tool_parser is invalid under Claude multi-turn tool calls
- https://github.com/MoonshotAI/Kimi-K2/issues/26 — closed, 2025-07-17 (fixed per reporter by sglang PR #6556 `[not opened]`; a later HF template commit is also cited).
- Components: SGLang `kimi_k2` parser x chat template x Claude Code-style multi-turn history (17.5k prompt tokens).
- Trigger: multi-turn with prior tool calls in history; non-streaming shown.
- Symptom: SILENT. Raw `<|tool_calls_section_begin|>...` returned in `content`, `tool_calls=[]`, yet `finish_reason='tool_calls'`. The emitted arguments are a quoted JSON string (`"{\"todos\": ...}"`), i.e. double-encoded.
- Root cause: not stated in the thread. My inference from the output: history rendered arguments as an already-stringified value, the model copied the double encoding, and the parser's regex did not accept it.
- Quote: "Output has unparsed tool calls content like `<|tool_call_begin|>`"
- Check: invariant `finish_reason == "tool_calls"` iff `tool_calls` non-empty; parser must parse what the template renders for a history tool call.

### D4. openai/harmony#57 (with HF openai/gpt-oss-120b discussion #69) — `<|return|>` vs `<|end|>` in multi-turn history; template vs spec mismatches
- https://github.com/openai/harmony/issues/57 — closed, 2025-08-10. https://huggingface.co/openai/gpt-oss-120b/discussions/69 — open, ~2025-08 (date parsed from page JSON).
- Components: Harmony spec/cookbook x reference renderer x HF Jinja template x `generation_config.json`.
- Trigger: any multi-turn gpt-oss conversation; tool calls with a user-visible preamble.
- Symptom: SILENT format drift between three "official" sources; one hard failure: missing `<|call|>` EOS means "the model continues to generate after outputting this and kind of goes off the rails."
- Root cause: the cookbook example keeps `<|return|>` in history while the reference code rewrites it to `<|end|>`; the HF template was written to match the library, not the spec; the template cannot represent a commentary preamble before a tool call and raises if both content and thinking are present on a tool-call message.
- Quote: "it appears that `<|return|>` in the history is converted to `<|end|>`, which is inconsistent with the example in the cookbook"
- Check: differential of rendered token ids between the HF template and the vendor's reference renderer over a transcript corpus.

### D5. openai/harmony#27 — Mismatch between model output and harmony tool call render
- https://github.com/openai/harmony/issues/27 — open, 2025-08-05; a patch for the tokenization part was released per OpenAI staff.
- Components: Harmony renderer (history) x model output order x tokenizer special-token handling.
- Trigger: multi-turn with a prior tool call in history; gpt-oss-20b particularly sensitive.
- Symptom: SILENT then CRASH. After one tool round-trip the model emits `<|channel|>commentary` twice or a doubled `<|constrain|>`, and the strict parser throws `unexpected tokens remaining in message header`.
- Root cause: two things. The renderer canonicalises recipient/channel order differently from what the model emits (declared intentional). And a Fireworks engineer found the library rendered `<|constrain|>` as ordinary text tokens rather than the single special token, so history never matched training.
- Quote: "Finally tracked it down. The difference is that the token ids had `<|constrain|>` tokenized as a non-special token."
- Check: token-level round-trip — `render(parse(model_tokens)) == model_tokens`, compared as ids, not strings (the string comparison passes here).

### D6. HF google/gemma-4-E2B-it discussion #44 — chat_template: keep tool-call reasoning across later user turns
- https://huggingface.co/google/gemma-4-E2B-it/discussions/44 — open PR, ~2026-07 (date parsed from page JSON).
- Components: vendor chat template reasoning gate x agent loop x prefix cache.
- Trigger: multi-turn; an assistant tool-call turn with `reasoning_content`, followed later by a new user message.
- Symptom: SILENT history rewrite. Reasoning that was rendered on turn N disappears on turn N+1; "27.5% prefix lost".
- Root cause: `thinking_gate` only keeps reasoning after the last user index unless `preserve_thinking` is set; one-line fix proposed. Same patch said to apply to the other Gemma 4 sizes.
- Quote: "An assistant turn that called a tool loses its `reasoning_content` as soon as a later user message exists."
- Check: prefix-stability — render(messages[:k]) must be a prefix of render(messages[:k+1]). The PR author used a linter called ChatLint for exactly this (`history_rewrite` check).

### D7. HF nvidia/DeepSeek-V3.1-NVFP4 discussion #2 — chat_template crash when assistant message omits the `content` key
- https://huggingface.co/nvidia/DeepSeek-V3.1-NVFP4/discussions/2 — open PR, ~2026-05 (date parsed from page JSON). The same fix is proposed on other DeepSeek-derived repos.
- Components: chat template x message normalisation in `transformers` (PR #45422 `[not opened]`).
- Trigger: any assistant tool-call message without textual content, once `content: None` is normalised to an absent key.
- Symptom: CRASH `UndefinedError: 'dict object' has no attribute 'content'` (latent at time of writing; predicted for the next transformers release).
- Root cause: template indexes `message['content']` in the tool-calls branch; "null" and "absent" are treated differently by Jinja.
- Quote: "the `tool_calls` branch reads `message['content']` directly, which raises when the key is absent."
- Check: template fuzzing over the null / absent / empty-string variants of every optional field.

### D8. vercel/ai#11802 — Bedrock tool call IDs incompatible with Mistral models ("must be a-z, A-Z, 0-9, with a length of 9")
- https://github.com/vercel/ai/issues/11802 — closed 2026-01-21 (PR #11863 `[not opened]`), opened 2026-01-15.
- Components: provider-generated tool-call id x Mistral validation of ids in history x agent SDK.
- Trigger: multi-turn; first call succeeds, sending the tool result back fails because the id the platform itself generated is echoed.
- Symptom: 4xx `ValidationException` on turn 2.
- Root cause: id format constraint enforced only on input history; the gateway (Bedrock Converse) mints ids that violate it. TGI#2986 reports the same 9-character rule.
- Quote: "Tool call id was i-nKGDr5g but must be a-z, A-Z, 0-9, with a length of 9."
- Check: echo test (the server's own tool-call response must be acceptable as history).

---

## E. TGI, LM Studio, mlx-lm

### E1. huggingface/text-generation-inference#2986 — Function/tool calling never resolves
- https://github.com/huggingface/text-generation-inference/issues/2986 — open (reopened), 2025-02-02; still reported on TGI 3.2.0 / 3.3.0.
- Components: TGI router input message schema x chat template.
- Trigger: multi-turn; history contains assistant `tool_calls` and a `tool` result. Hermes-3, Qwen2.5-72B, Llama-3, phi-4; LangGraph, Langflow, OpenAI client.
- Symptom: HANG/LOOP. The model re-issues the same tool call forever instead of answering.
- Root cause (commenter, pointing at `router/src/lib.rs`; not maintainer-confirmed): the input message type does not carry `tool_calls`, so the model never sees that it already called the tool. Users report switching to vLLM.
- Quote: "I suspect this is because the input message doesn't support `tool_calls` field, so the model don't know it already generated a tool_call response, so it returns tool_call again."
- Check: content conservation between request messages and rendered prompt; two-turn tool test must terminate.

### E2. lmstudio-ai/lmstudio-bug-tracker#1592 — Tool call parser scans inside <think> blocks
- https://github.com/lmstudio-ai/lmstudio-bug-tracker/issues/1592 — open, 2026-03-02; staff reproduced.
- Components: stream-scanning tool-call parser x reasoning block.
- Trigger: the model reasons about tool-call syntax in prose (debugging a tool format, researching model formats). Qwen3.5.
- Symptom: SILENT/failed parse; described as a recursive trap — reasoning about the failure reproduces it.
- Root cause: parser pattern-matches tool markers anywhere in the stream instead of tracking phase.
- Quote: "The `</think>` boundary is not respected as a parsing firewall."
- Check: adversarial prompts that make the model mention each marker inside reasoning and content.

### E3. lmstudio-ai/lmstudio-bug-tracker#1806 — fails to handle context overflow gracefully after large tool response
- https://github.com/lmstudio-ai/lmstudio-bug-tracker/issues/1806 — open, 2026-04-15.
- Components: tool-result injection x context-length enforcement x streaming error path.
- Trigger: a tool (Wikipedia MCP) returns ~12k tokens into a 4096-token context.
- Symptom: SILENT/QUALITY — garbage text (`Bee<|"|> extraar zerod toara/?`) or a generic self-introduction, no error. A commenter adds: with streaming the connection closes after a single `chat.start` event with no error, while non-streaming returns the correct error.
- Root cause: not diagnosed in thread; overflow is not rejected before inference.
- Quote: "LM Studio fails silently and breaks model interactions when a tool response (e.g., a full Wikipedia page) exceeds the configured **Context Length**"
- Check: oversize tool-result test, stream vs non-stream differential on the error path.

### E4. ml-explore/mlx-lm#1946 — Server drops message.tool_calls while reporting finish_reason="tool_calls"
- https://github.com/ml-explore/mlx-lm/issues/1946 — closed 2026-11-09 (fixed by #1973 `[not opened]` per reporter's verification), opened 2026-10-04.
- Components: tool-call parser failure path x response serialisation x finish-reason logic.
- Trigger: model emits a tool call the parser rejects. Single turn.
- Symptom: SILENT. `{"role":"assistant","content":null}` with `finish_reason: "tool_calls"` and 23 completion tokens.
- Root cause: formatter swallows unparseable text; finish reason was computed from the attempt, not from what parsed.
- Quote: "the formatter swallowing the rejected text, after which the response ships with no `tool_calls` while the finish logic still stamps `finish_reason="tool_calls"`"
- Check: invariant `finish_reason == "tool_calls"` iff `tool_calls` non-empty; token conservation.

---

## Also read (not full records)

- llama.cpp#15713 — Granite streaming crash `Invalid diff: ... not found at start of ...`; partial-JSON "healing marker" makes successive partial parses non-monotonic. Closed 2025-10.
- llama.cpp#27134 — regression: reply filed into `reasoning_content` when the generation prompt ends with `</think>`; a later commenter could not reproduce on master. Closed stale.
- llama.cpp#20768 — resuming an interrupted completion inserts `<think>` tags into output (regression, webui continue). Closed.
- llama.cpp#20663 — Codex + image tool output -> 400 "Output of tool call should be 'Input text'"; Responses-to-chat conversion rejects non-text tool results, breaking agents built on `@openai/agents`. Closed NOT_PLANNED.
- llama.cpp#15573 — gpt-oss without `--jinja`: every reply starts with `<|start|>assistant<|channel|>final<|message|>`; configuration, not a bug.
- llama.cpp#27363 — "silently drops Qwen3-Coder tool calls": user error in a custom grammar sampler, retracted.
- ollama#16383 — folded into B9. ollama#14958 — folded into B1. ollama#12064 — folded into B2. ollama#8531 — folded into B7.
- ollama#12187 — gpt-oss "not completing tool calls" with Open WebUI native function calling; no diagnosis in the part read. Open.
- ollama#10976 — thinking + tools + `format: json` gives empty output on qwen3; root cause unclear. Open.
- ollama#8552 — adding `.Tools` to a deepseek-r1 template makes the leading `<think>` disappear; not resolved in the part read. Closed.
- ollama#13017 — kimi-k2-thinking:cloud 500 `unmarshal: invalid character 'I'`: cloud backend returned plain-text "Internal Server Error" and the local proxy failed to parse it.
- ollama#19765 — "silent truncation at 65,536": reporter later found the run was served by llama-server, not Ollama; shows how hard attribution is. Closed.
- ollama#16648 — CLI display truncation of tool calls; not relevant.
- sglang#34259 — Kimi-K3 reasoning from a different request appearing in a response on 0.5.17; random, no root cause, not seen on main. Closed for inactivity. Worth a second look as a potential isolation bug.
- sglang#13514 — `tool_choice: "required"` forces a JSON-array grammar on GLM-4.x, whose native tool format is XML; infinite generation. Closed 2025-12.
- MoonshotAI/Kimi-K2#89 — `<|tool_calls_section_begin|>` appears in `reasoning_delta`; reported on SGLang, vLLM 0.12.0, and a Vertex endpoint. Open.
- openai/harmony#38 — `HarmonyError: unexpected tokens remaining in message header` kills the vLLM stream; users report it mostly in multi-turn and when output is truncated. Open.
- MiniMax-AI/MiniMax-M2#76 — 400 "tool result's tool id(...) not found" from the hosted API under OpenClaw / Claude Code / Open WebUI; goes away in a new session; no root cause. Open.
- ml-explore/mlx-lm#1011 — claim that MLX 4/8-bit checkpoints lose structured tool calls after 5-13 rounds while GGUF does not; maintainer could not reproduce (70/70 rounds). Closed.
- TGI#3198 — Gemma 3 template rejects `tool` role ("Conversation roles must alternate"); works when the tool result is sent as `user`; same model works in llama.cpp.
- K2-Vendor-Verifier#17 — published table used 4,000 samples, public set 2,000; self-run numbers looked alarming.

---

## Patterns

Counts are over the 45 full records unless noted; an issue can appear under more than one pattern.

### P1. render and parse are not inverses, and agents iterate the composition (9)
A1, A5, A13, D1, D3, D4, D5, B6, D6.
The server parses model output into an OpenAI-shaped message, the client echoes it, and the template renders it again. Anything the parse normalised (unicode escapes, whitespace, field order, stop token, opaque ids, string-vs-object arguments) comes back to the model in a form it did not write. Two distinct consequences:
- In-context imitation: the model copies the artifact and gets it wrong from turn 2 onward (A1 wrong codepoints, D1 EOS instead of a tool call, D5 doubled header tokens). Turn 1 is always fine, so single-turn tests pass.
- Prefix instability: the re-rendered history is not a prefix-extension of what was generated (A5, D6, B11), which shows up as cache misses but is really the same defect.
D5 is the sharpest case: the string round-trip was identical and only the token ids differed.
Simple check: token-level round-trip `render(parse(o)) == o` and prefix-monotonicity `render(m[:k])` is a prefix of `render(m[:k+1])`.

### P2. Reasoning has no agreed slot in the wire protocol, and every server calls its loss a client bug (6)
A12, B2, B10, C2, D6, B12; the same advice appears in A2's thread.
Qwen3.x, gpt-oss, DeepSeek V3.2 and Gemma 4 need the reasoning of tool-calling turns in history. Clients built for the OpenAI schema drop it. The resulting symptoms look like server parser bugs and differ per stack: tool call inside `reasoning_content` (A12), reasoning prose glued onto tool arguments then 500 (B2), final answer inside the think block (B10, C2). Maintainers of llama.cpp, Ollama and SGLang each closed or deflected with "client issue". None of the servers warns when a thinking model receives a tool-call turn without reasoning.
Surprising detail (B10): rendering an *empty* think block for those turns is worse than rendering none — 13/16 vs 0/16 empty finals in a replay.

### P3. Opaque identifiers are not opaque (4 records + 2 in "also read")
D1, D2, D8, B5; MiniMax-M2#76, TGI#2986's Mistral note.
`tool_call.id` is rendered verbatim into the prompt (Kimi) or validated on input (Mistral's 9 characters, Ollama cloud pairing). Hosted APIs normalise ids before templating; open deployments do not. This single difference accounts for 100% vs 13% success on identical weights and context in D1.
Check: metamorphic id renaming; echo test of the server's own response.

### P4. In-band control strings in the data plane (5 + 1)
B3, B4, C4, E2, A11; Kimi-K2#89.
Parsers and templates locate structure by string search, so a literal `</think>` or tool marker inside user text, tool output, reasoning, or assistant history is treated as structure. Agent workloads hit this naturally (reading code or docs about LLMs, debugging tool formats). Because the bad turn is stored in history, the corruption repeats every turn: B3 ran 193 identical tool calls and about 31M input tokens. C4's thread warns readers not to paste the tag into a model, i.e. the bug report itself is a trigger.
Check: per-role echo test for every special-token literal; delimiter matching by token id.

### P5. Templates assume a chat-shaped history; harnesses do not produce one (9)
A2, A4, A6, A14, A3, B5, B6, D7, E1; also TGI#3198.
Orphan tool results after compaction, mid-conversation system/developer messages, trailing assistant messages, `content` null vs absent, tool calls not declared in `tools`. The same constraint is resolved differently per server: llama.cpp returns 500 (A6), Ollama silently reorders (B11), TGI silently ignores the field (E1), Ollama local tolerates what Ollama cloud rejects (B5).
Agent-specific amplification: the history is replayed, so the failure is permanent for that session ("continuously responds with HTTP 500" in A2; "start a new conversation" as the workaround in A9 and MiniMax#76).
Check: a request-side well-formedness lint, plus rendering a corpus of real agent transcripts through every template in CI.

### P6. Parse failure is swallowed; the response is a well-formed nothing (7)
B1, E4, C1, C5, D3, A12, D1.
200 OK with empty content and no tool calls, tokens billed, and `finish_reason` contradicting the body (E4, D3: `tool_calls` with an empty list; D1: differs between streaming and non-streaming). Harnesses read this as "the model chose to stop". B1 shows how misleading it is: one reporter concluded there was a system-prompt size threshold, another that a valid call was being discarded; both were wrong.
Two invariants would flag all seven: `completion_tokens > 0` implies some output field is non-empty; `finish_reason == "tool_calls"` iff `tool_calls` is non-empty.

### P7. Grammar, parser and template are three derivations that must agree, and constraints move errors rather than removing them (6 + 1)
A10, A11, A8, A15, A7, C3; sglang#13514 from "also read".
- Grammar accepts what the parser rejects (A10); generated grammar does not compile for 22 tools (A10/#24658); trigger fires in a state the parser does not accept (A11).
- When the grammar disagrees with what the model wants to emit, output stays syntactically valid and becomes semantically wrong: a second parameter stuffed inside a string (A8), an optional parameter dropped (C3), unbounded generation (#13514). Schema validation does not catch A8.
- C3 is a fix-induced case: strict decoding was added to raise the vendor verifier's schema score and the complaint about dropped optionals arrived ten days later.
Check: sample from the grammar and feed the parser; differential constrained vs unconstrained.

### P8. Truncation is silent, layered, and reported with the post-truncation count (5)
B7, B8, B9, E3, C1.
Ollama trims twice (whole messages in the server, then to `num_ctx/2 + 2` in the runner) and `prompt_eval_count` shows what was kept, so the client cannot detect it. Long tool results are the usual cause (E3). Output-side truncation mid-tool-call turns into a 500 (B9) or a parser that waits forever for a closing marker (C1).
Check: head and tail canaries; client-side token count vs reported prompt tokens; truncate-at-every-position test for output parsers.

### P9. One server, several code paths with different semantics (9)
A7 (non-stream strict, stream lenient), E3 (stream drops the error), B6 and B12 (`/v1` vs native), B5 (cloud vs local), C5 and C1 (result depends on how text was chunked, which depends on load), D1 (finish_reason differs by mode), C6 (chunk shape).
C5 is the only record where load is a trigger for a correctness bug in the frontend: backlog coalesces chunks and the regex then loses a call.
Checks: stream vs non-stream differential; re-chunking invariance; endpoint differential on the rendered prompt.

### P10. Same weights, different behaviour, and the delta is undocumented glue (6)
D2 (schema accuracy 73% to 100% across vendors), D1 (88/88 hosted vs about 13% self-hosted), B4 and B3 (vendor API preserves the literal; a commenter: "Same task runs fine on the official DeepSeek API"), TGI#3198 and E1 (works on llama.cpp or vLLM, not TGI), B1 (thread discusses why the same weights behave under llama.cpp).
In each diagnosed case the difference was a preprocessing step the vendor performs and does not ship: id rewriting, guided decoding, template revision, escaping. A record/replay differential against the vendor endpoint (D2's design) finds these; nothing inside a single server does.

### P11. Responsibility gap in triage (observation, llama.cpp subset)
Of the 15 llama.cpp records, 7 were closed by the stale bot or as NOT_PLANNED (A1, A3, A4, A6, A7, A11, A12); for A11 and A12 GitHub lists later PRs that I did not open, so they may have been fixed indirectly. Maintainers explicitly attributed A2 and A12 to the client and A6 to the model vendor's template. The records with a fix I could read (A8, A14, A15, and A13 by reference) all reproduce in a single request or a single render call. Multi-turn boundary bugs tend to have no owner.

### What is specific to agentic multi-turn use
- Turn-2-onset failures (P1, P2, P3): every single-turn test passes.
- Poisoned history (P4, P5): one bad artifact is replayed forever; retries cannot help and loops burn tokens.
- Agent-sized requests as a trigger: 20+ tools and long system prompts (A8, A10), mid-conversation system messages (A6, B11), find/replace tools needing byte-exact arguments (A13), large file-writing arguments (B2, B9, C1), long tool results (B7, E3).
- Existing tooling seen in the wild: K2 Vendor Verifier (replay differential) and a template linter named ChatLint cited in D6. I found no tool that checks token-level round-trip or the P6 invariants.
