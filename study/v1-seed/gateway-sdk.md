# Gateway / proxy / SDK-adapter layer: issue records

Slice: the middle of the agent-to-serving chain. Gateways (LiteLLM, claude-code-router), provider adapters in agent SDKs (langchain-openai / langchain-core, Vercel AI SDK `openai-compatible`, pydantic-ai, openai-agents-python Chat Completions / LiteLLM adapters).

## Method and caveats

- Candidates came from 10 GitHub search API calls (titles only), then every issue below was fetched from its `github.com/<repo>/issues/<n>` HTML page and read from the embedded issue JSON (body + comments). 97 issue pages were opened; 45 get full records, the rest are listed under "Also read".
- "Read" means: the issue body (the first 1.4-5 KB; very long bodies with pasted logs were truncated) plus the first and last few comments. Root causes are taken from the issue text or maintainer comments, not from my own reading of the code. Where the root cause is the reporter's hypothesis and no maintainer or fix confirms it, the record says so.
- Quotes are verbatim from the issue page (markdown emphasis kept). Dates are issue creation dates. State is as of 2026-11-22.
- Not found despite searching: a LiteLLM issue about the response cache returning a stale tool call into an agent loop (one web search, nothing located; the search API quota ran out before a second attempt). OpenRouter "same model, different upstream, tool calling breaks" is only thinly documented in issues: I found capability-routing errors and a maintainer tracking issue, not a clean per-provider diff (see "Also read").
- Several reports and triage comments in these repos are written by coding agents on a maintainer's or user's behalf (pydantic-ai says so explicitly; claude-code-router#1629 says its diagnosis is model-generated). Two reports I read had a wrong first root cause that the reporter later corrected (litellm#32357, vercel/ai#16408). Treat reporter root causes with that in mind.

Symptom classes used: **4xx/5xx** (downstream rejects), **crash** (exception inside the SDK/gateway), **loop**, **SILENT** (dropped/duplicated/wrong content with a 200), **cost/quality**.

Check codes used in the "auto check" line:
- **S** stream re-assembly differs from the non-stream result for the same upstream answer
- **G** emitted stream violates the grammar of the dialect it claims to speak (block start/stop pairing, delta type vs block type, unique ids)
- **C** output-to-input closure: replay the layer's own response as next-turn history; the request must be accepted and semantically equal
- **R** round trip A to B to A (or a canary string placed in a reasoning/tool field must reach the upstream body)
- **W** outbound request well-formedness for the target dialect (strict schema, id uniqueness, call/result pairing)
- **N** none obvious

---

## LiteLLM (BerriAI/litellm)

### 1. BerriAI/litellm#37273
- **URL:** https://github.com/BerriAI/litellm/issues/37273
- **Title:** `/v1/messages` streaming emits two content_block_stop for one tool_use block → tools executed twice
- **State / date:** closed (fixed by #36033, regression tests #37356), 2026-08-18
- **Layers:** Claude Code / claude-agent-sdk (Anthropic Messages, SSE) → LiteLLM `/v1/messages` → Responses bridge → OpenAI-compatible backend
- **Trigger:** streaming + any tool call. Visible on turn 1; turn 2 then carries two `tool_result` blocks for one `tool_use_id`. Text-only responses are fine. Upstream stream is well-formed.
- **Symptom:** SILENT. Every tool runs twice, side effects doubled, history becomes invalid.
- **Root cause:** the bridge closes each tool_use block twice; strict Anthropic clients treat every `content_block_stop` as "block complete" and materialise the block again.
- **Quote:** "The root cause was that the Responses bridge closes tool_use blocks twice, so Claude Code ran tools twice"
- **Auto check:** G (one stop per start per index); also S.

### 2. BerriAI/litellm#44029
- **URL:** https://github.com/BerriAI/litellm/issues/44029
- **Title:** `/v1/messages` streaming merges parallel tool_calls from one chunk into a single tool_use block (non-Anthropic providers)
- **State / date:** closed (fix #46492 merged), 2026-10-01
- **Layers:** Claude Code → LiteLLM `/v1/messages` adapter → Mistral chat-completions stream
- **Trigger:** streaming + parallel tool calls arriving in a single chunk. Single calls and the non-stream path are correct. An earlier fix (#15315) covered only "one tool call per chunk".
- **Symptom:** SILENT corruption, then client-side validation error. One `tool_use` with `partial_json` = `{"file_path": "a.md"}{"file_path": "b.md"}{"pattern": "*.yml"}`; names and ids of later calls lost.
- **Root cause:** the block translator reads only `delta.tool_calls[0]`, and the delta translator concatenates every call's arguments while ignoring `tool_call.index`.
- **Quote:** "only looks at `choice.delta.tool_calls[0]`"
- **Auto check:** S, run over several chunkings of the same answer.

### 3. BerriAI/litellm#33678
- **URL:** https://github.com/BerriAI/litellm/issues/33678
- **Title:** ollama_chat streaming emits index=0 for every tool call, merging parallel tool calls into malformed JSON
- **State / date:** closed (fix #49183 merged 2026-11 after three closed PRs), 2026-07-17
- **Layers:** OpenAI-format agent (OpenCode etc.) → LiteLLM `ollama_chat` → Ollama `/api/chat`
- **Trigger:** streaming + 2 or more tool calls in one turn. The failure appears on the next turn, when the merged arguments string comes back as history.
- **Symptom:** SILENT corruption on turn N, 500 on turn N+1, mislabelled as `APIConnectionError` (really a `JSONDecodeError` in the request transform).
- **Root cause:** Ollama sends the right index at `function.index`; LiteLLM discards it and emits 0 for every call, so index-keyed clients concatenate arguments.
- **Quote:** "The error surfaces **one turn after** the turn that corrupted the history."
- **Auto check:** S. Related, read: #46543 (same parser replaces Ollama's tool call ids with random UUIDs; open).

### 4. BerriAI/litellm#32214
- **URL:** https://github.com/BerriAI/litellm/issues/32214
- **Title:** sanitize_tool_use_ids_in_anthropic_messages breaks multi-turn tool-use on vLLM/Kimi K2.7 pass-through (v1.91.0 regression)
- **State / date:** open (PR #40132 open), 2026-07-06
- **Layers:** Claude Code → LiteLLM `/v1/messages` pass-through (`custom_llm_provider: anthropic`) → vLLM serving Kimi K2.7
- **Trigger:** multi-turn tool history; reproducibly around the 5th-6th tool round. Ids generated by the model look like `functions.Bash:0`.
- **Symptom:** SILENT. Model returns thinking + empty text + `end_turn` with no tool_use; the agent halts. No error anywhere.
- **Root cause:** a fix for real-Anthropic id validation (#31094) rewrites every historical id to `functions_Bash_0` on all `/v1/messages` traffic. Kimi's chat template renders ids verbatim into the prompt, so the model sees ids it never produced.
- **Quote:** "the sanitize step silently mutates the conversation history the model sees on the next turn, with no opt-out"
- **Auto check:** N in general. A narrow one exists: same-dialect pass-through should leave history byte-identical.

### 5. BerriAI/litellm#24985
- **URL:** https://github.com/BerriAI/litellm/issues/24985
- **Title:** Anthropic-to-OpenAI adapter does not round-trip thinking blocks in multi-turn conversations
- **State / date:** closed (fix #37953 merged 2026-08 after five closed PRs), 2026-04-02
- **Layers:** Claude Code → LiteLLM `/v1/messages` → (a) Responses API backend (qwen), (b) chat-completions backend (Kimi)
- **Trigger:** turn 2 or later with a `thinking` block in assistant history.
- **Symptom:** (a) SILENT: prior reasoning is sent as visible assistant `output_text`. (b) 4xx from Kimi: "thinking is enabled but reasoning_content is missing".
- **Root cause:** path (a) maps thinking blocks to `output_text` instead of a `reasoning` item; path (b) sets the internal `thinking_blocks` field but not `reasoning_content`.
- **Quote:** "Anthropic `thinking` blocks in assistant message history are converted to `{"type": "output_text"}` instead of a top-level `{"type": "reasoning"}` item."
- **Auto check:** R.

### 6. BerriAI/litellm#41392
- **URL:** https://github.com/BerriAI/litellm/issues/41392
- **Title:** hosted_vllm drops reasoning_content from replayed assistant messages since 1.100.0
- **State / date:** closed (fix #43599 merged), 2026-09-16
- **Layers:** OpenAI-format agent → LiteLLM `hosted_vllm` → vLLM (`--reasoning-parser qwen3`)
- **Trigger:** turn 2 or later with `reasoning_content` on the replayed assistant message.
- **Symptom:** SILENT drop (vLLM accepts the request either way).
- **Root cause:** regression introduced by the fix for record 5 (#37953), which added stripping of `reasoning_content` in the hosted-vLLM message transform. Sibling #41301 hit `fireworks_ai` in the same release.
- **Quote:** "Likely regression source: #37953, which added removal of `reasoning_content` in the hosted-vLLM message transformation"
- **Auto check:** R with a canary. The reporter did exactly this by hand (marker string `ORBIT-7319` in `reasoning_content`, compared across versions).

### 7. BerriAI/litellm#47931
- **URL:** https://github.com/BerriAI/litellm/issues/47931
- **Title:** Groq rejects the next turn after a streamed reasoning reply because reasoning_content is sent back
- **State / date:** closed (fix #48268, v1.109.0-rc.1), 2026-10-22
- **Layers:** google/adk-python `LiteLlm` model → LiteLLM `groq/` → Groq
- **Trigger:** streaming + turn 2. Non-streaming replies keep Groq's own `reasoning` key and are unaffected.
- **Symptom:** 4xx on every second request of a multi-turn or tool-calling conversation.
- **Root cause:** the stream parser renames `delta.reasoning` to `reasoning_content`; the request side strips other response-only fields but not this one, and Groq rejects unknown keys.
- **Quote:** "so `reasoning_content` goes back to Groq on the next turn and Groq rejects it"
- **Auto check:** C (the issue's own repro is `stream_chunk_builder` output fed back as history).

### 8. BerriAI/litellm#26395
- **URL:** https://github.com/BerriAI/litellm/issues/26395
- **Title:** DeepSeek V4 Pro fails in multi-turn conversations - reasoning_content stripped from assistant messages
- **State / date:** closed as completed (linked PRs #26660 / #30233 still open), 2026-04-24
- **Layers:** any client → LiteLLM `deepseek/` (also the `/v1/responses` → chat bridge, per a Codex CLI user) → DeepSeek
- **Trigger:** turn 2 or later; thinking is on by default for the model.
- **Symptom:** 4xx on every turn after the first.
- **Root cause:** the provider contract flipped between model generations and the gateway's strip policy still encoded the old one. Follow-up #42310 (open, read): the later back-fill is gated on a `thinking` request flag that OpenAI-compatible clients never send.
- **Quote:** "**Old behavior (deepseek-reasoner / R1):** `reasoning_content` must **NOT** be passed back in subsequent turns — passing it causes a 400 error."
- **Auto check:** W, but only with a per-model contract table. From #42310: "A hand-written single-turn curl passes; the real agent loop dies."

### 9. BerriAI/litellm#32188
- **URL:** https://github.com/BerriAI/litellm/issues/32188
- **Title:** `use_chat_completions_url_for_anthropic_messages` forwards non-spec `thinking_blocks` field to chat/completions upstreams — 400 on strict providers, breaks Claude Code multi-turn
- **State / date:** open (PR #32195 closed unmerged; confirmed still present on v1.103.0-rc.1), 2026-07-05
- **Layers:** Claude Code → LiteLLM `/v1/messages` → Azure-hosted OpenAI-compatible chat completions
- **Trigger:** turn 2 or later with thinking blocks echoed in history.
- **Symptom:** 4xx on strict upstreams: `Extra inputs are not permitted, field: 'messages[2].thinking_blocks'`.
- **Root cause:** LiteLLM's internal carrier field for thinking is attached to the outbound chat message and survives serialisation.
- **Quote:** "Lenient providers silently accept a non-spec field."
- **Auto check:** W against a strict mock of the target dialect.

### 10. BerriAI/litellm#37973
- **URL:** https://github.com/BerriAI/litellm/issues/37973
- **Title:** Gemini receives the previous turn's reasoning twice when an assistant message has both reasoning_content and a signed thinking block
- **State / date:** closed (fixed in #44661), 2026-08-22
- **Layers:** OpenAI-format client → LiteLLM → Gemini
- **Trigger:** turn 2 or later, replaying LiteLLM's own Gemini response (which sets both fields from the same parts).
- **Symptom:** cost + duplicated prompt content.
- **Root cause:** two independent `if` branches each append the same reasoning text, once as a `thought` part and once as a `thoughtSignature` part. The tool-call case already had a guard; this case did not.
- **Quote:** "Gemini bills every replayed copy as the previous turn's full reasoning token count on gemini-3 and newer models"
- **Auto check:** C (no content duplicated after response → request).

### 11. BerriAI/litellm#48384
- **URL:** https://github.com/BerriAI/litellm/issues/48384
- **Title:** Anthropic server_tool_use (web search) is returned as a pending tool_call on /v1/chat/completions, so agent clients loop
- **State / date:** closed (fix #48385 merged), 2026-10-26
- **Layers:** OpenAI-protocol agent (LangChain-style, LibreChat) → LiteLLM chat completions → Anthropic with server-side web search
- **Trigger:** model runs a server-side tool; both stream and non-stream.
- **Symptom:** loop until the client's recursion limit; cost.
- **Root cause:** `server_tool_use` (already executed upstream) is mapped to an OpenAI `tool_calls` entry next to `finish_reason: "stop"`. A commenter found the same boundary crossed in three code paths.
- **Quote:** "In one production run a single user question produced 26 upstream calls and about 792k input tokens, roughly $2.18, before the client gave up"
- **Auto check:** W on the response (`finish_reason == "stop"` with non-empty `tool_calls`).

### 12. BerriAI/litellm#48716
- **URL:** https://github.com/BerriAI/litellm/issues/48716
- **Title:** OpenAI-compatible streaming keeps finish_reason "stop" when the response has tool calls, non-streaming reports "tool_calls"
- **State / date:** closed (fix #49388 merged), 2026-10-28; present "as far back as v1.80.0"
- **Layers:** agent → LiteLLM `openai/` or `hosted_vllm/` → OpenAI-compatible server that ends a tool-call turn with `stop`
- **Trigger:** streaming only.
- **Symptom:** SILENT. Clients that branch on `finish_reason` treat the turn as final and never run the tool.
- **Root cause:** both paths normalise stop → tool_calls, but the streaming one depends on a flag these chunks never set.
- **Quote:** "In the stream the rewrite depends on `self.tool_call`, and that flag stays False for these chunks, so it never fires"
- **Auto check:** S. Related, read: #50530 (Responses-to-Chat streaming ends with `stop` after a streamed tool call; open).

### 13. BerriAI/litellm#53159
- **URL:** https://github.com/BerriAI/litellm/issues/53159
- **Title:** Responses bridge drops parallel tool-call arguments when OpenAI sends them only in `function_call_arguments.done`
- **State / date:** closed (fix #53306 merged), 2026-11-20
- **Layers:** chat-completions client → LiteLLM chat → Responses bridge → OpenAI Responses API
- **Trigger:** streaming + 2 or more parallel tool calls + upstream uses the "done-only" event pattern. Nondeterministic: 25 of 60 streams lost arguments on one day, 0 of 60 the next after upstream behaviour changed.
- **Symptom:** SILENT. Tool calls arrive with ids and names but empty arguments.
- **Root cause:** the stream translator forwards arguments only from `.delta` events.
- **Quote:** "It does not handle `function_call_arguments.done`."
- **Auto check:** S (or: streamed deltas vs the final `response.completed` object).

### 14. BerriAI/litellm#27078
- **URL:** https://github.com/BerriAI/litellm/issues/27078
- **Title:** GoogleGenAI adapter produces duplicate tool_call_ids for repeated functionCall parts
- **State / date:** closed as not planned by the stale bot; still reproduces on v1.109.0 per a 2026-11-13 comment; PR #49665 open. Created 2026-05-03
- **Layers:** Gemini `generateContent`-format client → LiteLLM GoogleGenAI adapter → OpenAI-format backend
- **Trigger:** history in which the same function is called more than once.
- **Symptom:** SILENT mis-binding of results to calls; 4xx on providers that enforce id uniqueness.
- **Root cause:** Gemini has no call ids, so the adapter synthesises `call_<function name>`.
- **Quote:** "Both tool_calls have id="call_get_weather""
- **Auto check:** W (id uniqueness in the translated history).

### 15. BerriAI/litellm#41290
- **URL:** https://github.com/BerriAI/litellm/issues/41290
- **Title:** Cohere v2 chat: synthetic tool_call.index field leaks back into request, breaks multi-turn tool calling
- **State / date:** open (PRs #41332, #50674 open), 2026-09-15
- **Layers:** OpenAI-format client → LiteLLM `cohere_chat` → Cohere Chat v2
- **Trigger:** turn 2 (assistant tool call replayed), non-streaming.
- **Symptom:** 5xx from the proxy wrapping Cohere's "unknown field: parameter 'index'".
- **Root cause:** the non-stream response path types tool calls as the streaming-delta shape and adds `index`; the request path inherits the OpenAI pass-through and never strips it.
- **Quote:** "this field is manufactured by LiteLLM"
- **Auto check:** C. Related, read: #50672 (history that started on Gemini or Claude is forwarded to Cohere unchanged; `provider_specific_fields`, `extra_content`, `reasoning_content` each cause a 422).

### 16. BerriAI/litellm#26554
- **URL:** https://github.com/BerriAI/litellm/issues/26554
- **Title:** Anthropic /v1/messages → Bedrock Converse 400 "text field is blank" when assistant message contains empty leading text block (Claude Code compatibility)
- **State / date:** closed as not planned (stale), 2026-04-26
- **Layers:** Claude Code → LiteLLM `/v1/messages` → Bedrock Converse
- **Trigger:** streaming response (LiteLLM emits an empty leading text block) followed by turn 2.
- **Symptom:** 4xx from Bedrock on the next request.
- **Root cause:** the earlier empty-text filter (#20390 / #15850) was applied on the chat-completions → Bedrock path only.
- **Quote:** "Claude Code (and the Anthropic SDK generally) stores that empty text block as part of the assistant turn."
- **Auto check:** C. Related, read: #43848 (Responses → chat translation emits `content: [{"type":"text","text":""}]`; Z.ai rejects every resumed session; open).

### 17. BerriAI/litellm#44657
- **URL:** https://github.com/BerriAI/litellm/issues/44657
- **Title:** /v1/responses streaming: reasoning output_item.done omits encrypted_content (Bedrock Claude), so clients replay unsigned thinking and thinking is dropped on tool turns
- **State / date:** open (PR #47271 open), 2026-10-05
- **Layers:** Responses-API coding agent → LiteLLM `/v1/responses` → Bedrock Claude (Converse)
- **Trigger:** streaming + thinking + tool loop. Only the first turn after each user prompt keeps thinking.
- **Symptom:** quality degradation with a 200 (`reasoning_tokens: 0`); the only trace is a proxy log line, fired "about once per request".
- **Root cause:** signed thinking is put only in the final `response.completed` event; a client that builds history from `output_item.done` replays it unsigned, and a guard then drops the `thinking` param.
- **Quote:** "Dropping 'thinking' param because the last assistant message with tool_calls has no thinking_blocks. The model won't use extended thinking for this turn."
- **Auto check:** S (per-item events vs final object).

### 18. BerriAI/litellm#49046
- **URL:** https://github.com/BerriAI/litellm/issues/49046
- **Title:** `chatgpt/` provider drops encrypted reasoning on `/v1/messages`, so it is never replayed between tool calls
- **State / date:** closed (fix #49076, v1.108.4), 2026-10-29
- **Layers:** Claude Code → LiteLLM `/v1/messages` → chat completions → Responses bridge → ChatGPT/Codex backend (three translations)
- **Trigger:** tool loop, turn 2 or later.
- **Symptom:** SILENT quality/cost loss.
- **Root cause:** three independent loss points: the chat → Anthropic adapter ignores `reasoning_items`; the stream wrapper drops a delta whose only content is `thinking_blocks`; the inbound side strips the encrypted blocks on the assumption that the chat path never ends in Responses. An earlier fix (#40451) covered a sibling path only.
- **Quote:** "Every tool-call turn starts reasoning from scratch."
- **Auto check:** R over the composed path.

### 19. BerriAI/litellm#40364
- **URL:** https://github.com/BerriAI/litellm/issues/40364
- **Title:** `encrypted_content_affinity` does not cover the Chat Completions → Responses bridge, so multi-turn requests carrying `reasoning_items` are routed to the wrong deployment (400 `invalid_encrypted_content`)
- **State / date:** open (PR #40377 open), 2026-09-09
- **Layers:** chat client → LiteLLM router over several Azure deployments → Responses bridge
- **Trigger:** turn 2 or later carrying encrypted reasoning + load balancing.
- **Symptom:** 4xx hidden by retries (1-3 rejected upstream calls per follow-up turn); a real failure when the originating deployment is in cooldown.
- **Root cause:** the affinity check inspects only the Responses `input` field, and the bridge does not encode the deployment id into item ids, so opaque state is sent to a deployment that did not issue it.
- **Quote:** "Every deployment other than the one that produced the reasoning item rejects the request with `400 invalid_encrypted_content`."
- **Auto check:** N.

### 20. BerriAI/litellm#49795
- **URL:** https://github.com/BerriAI/litellm/issues/49795
- **Title:** a reasoning-only prefix sets sent_first_chunk, so a mid-stream failure loses its fallback even though the client received nothing
- **State / date:** open (PR #49797 open), 2026-11-03
- **Layers:** client ← LiteLLM stream wrapper + Router fallback ← reasoning model
- **Trigger:** streaming + reasoning deltas + upstream dies mid-stream.
- **Symptom:** provider error surfaced instead of falling back.
- **Root cause:** one flag answers two questions ("can this stream be resumed" and "has the client seen anything usable"). A commenter reports the obvious fix has the mirror bug, which they say they shipped and had to revert: keying on text content restarts a stream the client already holds tool calls from.
- **Quote:** "`sent_first_chunk` flips on the first delta of **any** kind, reasoning included"
- **Auto check:** N (needs fault injection at each stream position).

### 21. BerriAI/litellm#32357
- **URL:** https://github.com/BerriAI/litellm/issues/32357
- **Title:** /v1/messages adapter mis-encodes reasoning models: thinking_delta streamed inside a text block (+ duplicate message_start) → empty content in Anthropic SDK / Claude Code
- **State / date:** shown closed (fix #52116 merged); a maintainer comment on 2026-11-11 says it is being reopened because streams still end without `signature_delta`. Created 2026-07-07
- **Layers:** Claude Code / Anthropic SDK → LiteLLM `/v1/messages` → OpenAI-compatible reasoning backend (vLLM / SGLang)
- **Trigger:** streaming + backend streams `reasoning_content` first. Worst when a tool-session turn is reasoning-only.
- **Symptom:** SILENT. Assembled message is empty; Claude Code aborts the turn.
- **Root cause:** a block is opened as `text` before the first chunk's type is known, then `thinking_delta` events are sent into it. The reporter's first root-cause pointer was wrong and was corrected in a comment.
- **Quote:** "a `thinking_delta` arriving in a `text` block is **silently dropped**"
- **Auto check:** G. Related, read: #30765 (first `text_delta` after thinking → text transition dropped; fixed), #31560 (duplicate).

### 22. BerriAI/litellm#47576
- **URL:** https://github.com/BerriAI/litellm/issues/47576
- **Title:** /v1/messages streaming emits synthetic empty text block with stop_reason='end_turn' on 0-output / thinking-only / aborted streams
- **State / date:** open (PR #48343 open), 2026-10-20
- **Layers:** Claude Code → LiteLLM `/v1/messages` → Gemini / GLM / OpenAI chat / Responses
- **Trigger:** streaming + upstream ends with no output or an error finish reason (`MALFORMED_FUNCTION_CALL`, `network_error`, ...).
- **Symptom:** SILENT. HTTP 200, empty text, `end_turn`; the agent stops with no reply.
- **Root cause:** earlier PRs mapped error finish reasons to `"stop"`, which the Anthropic wrapper maps to `end_turn`, and the wrapper synthesises an empty text block.
- **Quote:** "receiving `stop_reason: "end_turn"` with empty text on two consecutive attempts causes the harness to mark the agent turn as completed and stop the agent with **zero visible reply**"
- **Auto check:** N (needs upstream fault injection; the invariant is "an error class never maps to a success class").

---

## LangChain (langchain-ai/langchain)

### 23. langchain-ai/langchain#31511
- **URL:** https://github.com/langchain-ai/langchain/issues/31511
- **Title:** unable to handle inconsistent tool call indices with streaming output when using Qwen3
- **State / date:** closed; PR #32160 merged, then a maintainer commented "Actually, reverting this" and recommended the dedicated `langchain-qwq` package. Created 2025-06-06
- **Layers:** LangGraph `create_react_agent` → `ChatOpenAI` → Qwen3 behind an OpenAI-compatible server
- **Trigger:** streaming + the model calling the second of two bound tools. A commenter gets a 400 on the following request with `streaming=True` only.
- **Symptom:** SILENT. One real tool call becomes two erroneous ones after `generate_from_stream`.
- **Root cause:** `merge_lists` merges chunks only when `index` values are equal; this server changes the index mid-call.
- **Quote:** "The initially appearing tool call index will show 1, and subsequent ones will show 0."
- **Auto check:** S.

### 24. langchain-ai/langchain#34654
- **URL:** https://github.com/langchain-ai/langchain/issues/34654
- **Title:** Error in create_agent() when enable "messages" streaming mode: 'Error:  is not a valid tool'
- **State / date:** open (fix PRs #34671, #35678 abandoned or closed), 2026-01-08
- **Layers:** `create_agent` with `stream_mode="messages"` → `ChatOpenAI` → self-hosted OpenAI-compatible service
- **Trigger:** streaming + tool-call chunks that carry `index=None`.
- **Symptom:** tool call with an empty name is dispatched; a commenter reports a 422 on the next request.
- **Root cause (commenters, no maintainer confirmation):** chunks without an index are not merged, so each fragment becomes its own partial tool call.
- **Quote:** "These malformed chunks are later re-assembled into invalid tool_calls"
- **Auto check:** S. Related, read: #31634 (Qwen3 chunks with `index: None`, `id: '0'` produce five `invalid_tool_calls`; closed as not planned).

### 25. langchain-ai/langchain#37390
- **URL:** https://github.com/langchain-ai/langchain/issues/37390
- **Title:** ChatDeepSeek drops reasoning_content on outbound requests, breaking multi-turn / tool-using flows with reasoner models
- **State / date:** closed; six PRs closed; maintainer re-ran it in June 2026 and it no longer reproduced against the then-current DeepSeek API. Created 2026-05-13
- **Layers:** LangGraph react agent → `ChatDeepSeek` (subclass of `BaseChatOpenAI`) → DeepSeek
- **Trigger:** turn 2, right after the first tool call.
- **Symptom:** 4xx.
- **Root cause:** inbound conversion stores `reasoning_content` in `additional_kwargs`; the inherited outbound serialiser does not write it back. The provider later relaxed the requirement, so the same code went from broken to working without a client change.
- **Quote:** "DeepSeek's reasoner models require the prior turn's `reasoning_content` to be echoed back on each multi-turn request"
- **Auto check:** C.

### 26. langchain-ai/langchain#34328
- **URL:** https://github.com/langchain-ai/langchain/issues/34328
- **Title:** OpenRouter / LiteLLM / OpenAI API compatibility across providers / proxies
- **State / date:** open tracking issue, 2025-12-12
- **Layers:** `ChatOpenAI` → OpenRouter / LiteLLM / other OpenAI-compatible endpoints → Gemini, Claude, Grok, ...
- **Trigger:** any non-standard field: `reasoning_content`, `reasoning_details`, Gemini thought signatures (turn 2 after a tool call), `cache_control`.
- **Symptom:** SILENT drop of reasoning; 4xx for missing thought signatures.
- **Root cause:** a deliberate policy. The adapter implements the official spec only, while users point it at every compatible endpoint. Resolved by a separate `langchain-openrouter` package (#35211).
- **Quote:** "It is not practical for `ChatOpenAI` to handle each addition that third party providers make to the Chat Completions standard."
- **Auto check:** R would flag the drop, but the drop is intended. Related, read: #34706 (maintainer: "Many issues have been opened regarding this. Are you using a router?"), #34056 (thought signatures via OpenRouter).

### 27. langchain-ai/langchain#33709
- **URL:** https://github.com/langchain-ai/langchain/issues/33709
- **Title:** `AnthropicPromptCachingMiddleware` breaks model fallback with `cache_control` param
- **State / date:** closed (fix #37867 merged after three closed PRs), 2025-10-29
- **Layers:** `create_agent` middleware stack → `ChatAnthropic` (primary) → `ModelFallbackMiddleware` → `ChatOpenAI`
- **Trigger:** primary model fails and the fallback fires. No multi-turn needed.
- **Symptom:** crash: `AsyncCompletions.create() got an unexpected keyword argument 'cache_control'`. The fallback fails exactly when it is needed.
- **Root cause:** a provider-specific mutation is applied before the fallback layer picks the model and is not re-evaluated for the fallback target.
- **Quote:** "OpenAI receives messages with cache_control parameter"
- **Auto check:** W on the fallback path (request built for A, validated against B).

---

## Vercel AI SDK (vercel/ai)

### 28. vercel/ai#18962
- **URL:** https://github.com/vercel/ai/issues/18962
- **Title:** @ai-sdk/openai-compatible: Gemini thought_signature not echoed on multi-turn tool calls when the provider has a custom name
- **State / date:** closed (fix #18964, ai 7.0.70), 2026-08-17
- **Layers:** AI SDK → `createOpenAICompatible({ name: 'my-gateway' })` → gateway → Gemini 3
- **Trigger:** turn 2 after a tool call + any provider name other than `google` (the normal gateway setup).
- **Symptom:** 4xx from Google.
- **Root cause:** the signature is stored under the provider's own metadata key and read back only from a hard-coded `google` key.
- **Quote:** "the capture side and the echo side disagree on the providerOptions namespace"
- **Auto check:** C under a non-default provider name. Related, read: google/adk-python#4650 (ADK's LiteLlm wrapper lost `provider_specific_fields` between 1.23.0 and 1.26.0; same 400).

### 29. vercel/ai#20203
- **URL:** https://github.com/vercel/ai/issues/20203
- **Title:** openai-compatible: empty `tool_calls: []` array in every delta fragments reasoning into one reasoning-start/end cycle per chunk
- **State / date:** closed (fix #20253, ai 7.0.93), 2026-09-02
- **Layers:** OpenAI-compatible gateway (glm-5.3) → `@ai-sdk/openai-compatible` stream parser → UI (opencode)
- **Trigger:** streaming + reasoning + a gateway that puts `"tool_calls": []` in every delta.
- **Symptom:** SILENT structural corruption: one reasoning span becomes N one-token reasoning blocks.
- **Root cause:** `delta.tool_calls != null` is used as "tool calls started" and closes the active reasoning block.
- **Quote:** "Since `[] != null` is `true`, the check passes"
- **Auto check:** S, with `null` / `[]` / `""` treated as one equivalence class when generating streams.

### 30. vercel/ai#18999
- **URL:** https://github.com/vercel/ai/issues/18999
- **Title:** Unparseable tool-call inputs are double-encoded on replay (convertToModelMessages rawInput + openai serializeToolCallArguments) → 400 on strict OpenAI-compatible backends
- **State / date:** closed as not planned, superseded by #19274 (narrower fix), 2026-08-18
- **Layers:** UI message store → `convertToModelMessages` → `@ai-sdk/openai` serialiser → DashScope compatible mode
- **Trigger:** turn 2 or later after a tool call whose streamed arguments were invalid JSON.
- **Symptom:** 4xx on every continuation, so the model never sees the tool error and cannot self-correct.
- **Root cause:** one step puts the raw string in the `input` slot, the next JSON-stringifies unconditionally. Each is reasonable alone.
- **Quote:** "`api.openai.com` tolerates this (it does not re-parse `arguments` on replay), so the defect is latent there."
- **Auto check:** W (`arguments` must decode to an object).

### 31. vercel/ai#13466
- **URL:** https://github.com/vercel/ai/issues/13466
- **Title:** @ai-sdk/openai-compatible sends content:"" for assistant messages with only tool calls, causing Bedrock ValidationException
- **State / date:** closed (fix #13744 merged after five closed PRs), 2026-03-16
- **Layers:** AI SDK → `openai-compatible` → Bedrock-backed OpenAI-compatible endpoint
- **Trigger:** turn 2 or later with a tool-only assistant message in history.
- **Symptom:** 4xx.
- **Root cause:** `text` is initialised to `""` and always sent as `content`; the same pattern existed in `@ai-sdk/openai`.
- **Quote:** "After 2-5 rounds, an assistant message with only tool-call parts is sent with `content: ""`"
- **Auto check:** W against a strict target.

### 32. vercel/ai#15789
- **URL:** https://github.com/vercel/ai/issues/15789
- **Title:** @ai-sdk/openai-compatible reuses txt-0 text part ID across TEXT -> TOOL -> TEXT streams
- **State / date:** closed as completed after being reproduced on `main` and `release-v6.0` (four linked PRs closed), 2026-06-03
- **Layers:** OpenAI-compatible stream → AI SDK stream parts → UI adapter (Mastra `toUIMessage`)
- **Trigger:** streaming, multi-step text → tool → text.
- **Symptom:** SILENT reordering in the stored UI message: text before and after the tool call is merged into one part.
- **Root cause:** the adapter hard-codes the id `txt-0` at all three emission points. A commenter notes the groq and deepseek providers share the pattern.
- **Quote:** "It is the OpenAI-compatible adapter's own synthetic string ID, `txt-0`."
- **Auto check:** G (part ids unique within a response).

---

## pydantic-ai (pydantic/pydantic-ai)

### 33. pydantic/pydantic-ai#5869
- **URL:** https://github.com/pydantic/pydantic-ai/issues/5869
- **Title:** Anthropic mapper re-renders unsigned/foreign `ThinkingPart`s as literal `<thinking>` text in the prompt — model mimics it and leaks reasoning into user-visible answers
- **State / date:** closed (fix #6692 merged), 2026-06-11
- **Layers:** pydantic-ai history → `AnthropicModel._map_message` → Anthropic
- **Trigger:** turn 2 or later; history holds a thinking part with no valid signature or from another provider (for example an OpenAI model in a `FallbackModel` chain, or persisted history).
- **Symptom:** SILENT. The model starts writing `<thinking>` tags in visible answers; persisted history makes it self-sustaining.
- **Root cause:** thinking that cannot be sent natively is downgraded to assistant text, which the model then treats as its own prior style.
- **Quote:** "The model then sees `<thinking>…</thinking>` as **its own prior visible words**, imitates the style, and starts emitting `<thinking>` tags inside its plain-text answers."
- **Auto check:** N. Related, read: #7908 (Bedrock: a thinking-only response is re-sent downgraded the same way and the API rejects it deterministically; open).

### 34. pydantic/pydantic-ai#8776
- **URL:** https://github.com/pydantic/pydantic-ai/issues/8776
- **Title:** Duplicate tool_call_id silently mis-binds tool execution (last call wins for every slot)
- **State / date:** closed (fix #8782: raise instead), 2026-09-25
- **Layers:** model response with repeated or empty tool-call ids → pydantic-ai tool executor → history
- **Trigger:** parallel tool calls sharing an id (empty-string ids count).
- **Symptom:** SILENT. The first tool never runs; both slots run the last tool; history shows distinct calls with returns that belong to the last one.
- **Root cause:** validated calls are stored in a dict keyed by `tool_call_id`.
- **Quote:** "Silent wrong side effects + lying history — high severity for agents."
- **Auto check:** W on the response (id uniqueness). Related, read: #11120 (open: such a history, replayed, is rejected by six providers).

### 35. pydantic/pydantic-ai#11372
- **URL:** https://github.com/pydantic/pydantic-ai/issues/11372
- **Title:** UI adapters prepend server-side `message_history` to the client's full message list, so every prior turn reaches the model twice
- **State / date:** closed (fix #11431 adds an opt-in mode and a warning), 2026-10-26
- **Layers:** AI SDK `useChat` / AG-UI client (send the whole conversation each time) → pydantic-ai UI adapter with server-held history → model
- **Trigger:** turn 2 or later, when following the documented "persist history server-side" advice.
- **Symptom:** SILENT + cost. The model sees every earlier turn twice.
- **Root cause:** two layers each assume they own the history; nothing dedupes. Dedup by id does not work because only user messages keep the client's id.
- **Quote:** "following that advice literally sends every earlier turn twice"
- **Auto check:** N (a duplicate-message detector on the outbound request would catch it).

### 36. pydantic/pydantic-ai#11476
- **URL:** https://github.com/pydantic/pydantic-ai/issues/11476
- **Title:** DeepSeek thinking: text-only assistant turn isn't backfilled with reasoning_content, so a ToolOutput retry 400s
- **State / date:** open (PR #11542 closed by the assignment bot), 2026-10-27
- **Layers:** pydantic-ai `OpenAIChatModel` → DeepSeek
- **Trigger:** thinking + a retry after the model answered in plain text instead of calling the output tool. Intermittent: "48 prompts × 3 runs gave 9 of these 400s".
- **Symptom:** 4xx.
- **Root cause:** the back-fill of the thinking field only runs on assistant turns that have `tool_calls`.
- **Quote:** "A text-only assistant turn is never backfilled, so this retry path still fails on `main`."
- **Auto check:** W with the provider's contract.

---

## openai-agents-python (openai/openai-agents-python)

### 37. openai/openai-agents-python#4727
- **URL:** https://github.com/openai/openai-agents-python/issues/4727
- **Title:** Streamed tool-call turns from Chat Completions providers poison the session: replay produces an invalid message sequence and every later turn 400s
- **State / date:** closed (fix #4728 merged), 2026-08-28
- **Layers:** Chat Completions provider stream → SDK (Responses-style items) → `Converter.items_to_messages` → Chat Completions
- **Trigger:** streaming + provider emits tool-call deltas before the same turn's text; then turn 2.
- **Symptom:** 4xx on every later turn; sessions already persisted are unrecoverable.
- **Root cause:** the stream handler keeps stream order `[function_call, message]`; replay then emits two adjacent assistant messages before the tool result. The non-stream path orders them `[message, function_call]`.
- **Quote:** "Same model, same turn: non-streamed works, streamed poisons the session"
- **Auto check:** S and C. Related, read: #5342 (the two-message case; closed as not planned pending a real-world producer).

### 38. openai/openai-agents-python#6114
- **URL:** https://github.com/openai/openai-agents-python/issues/6114
- **Title:** Chat Completions streaming merges parallel tool calls when the server omits the tool call index
- **State / date:** open, 2026-11-20
- **Layers:** Gemini OpenAI-compatible endpoint → `OpenAIChatCompletionsModel.stream_response`
- **Trigger:** streaming + parallel tool calls + no `index` on deltas.
- **Symptom:** SILENT. One merged call, second call gone. A commenter reports a hard failure instead when `buffer_streamed_tool_calls=True`.
- **Root cause:** the handler keys streamed calls on `tc_delta.index`.
- **Quote:** "the completed response holds one `function_call` whose `arguments` is `{"city":"Taipei"}{"city":"Kaohsiung"}`"
- **Auto check:** S. The reporter found it by replaying a recorded provider stream through the SDK (`llm-stream-check`).

### 39. openai/openai-agents-python#5454
- **URL:** https://github.com/openai/openai-agents-python/issues/5454
- **Title:** Chat Completions models drop the conversation history when conversation_id/previous_response_id are set
- **State / date:** open, 2026-10-30
- **Layers:** Runner's server-conversation tracker (a Responses concept) → `OpenAIChatCompletionsModel`
- **Trigger:** `conversation_id` / `previous_response_id` set + a second model request in the run (after a tool call or handoff).
- **Symptom:** 4xx, or SILENT context loss where the endpoint accepts a lone tool message.
- **Root cause:** the adapter warns that it ignores server-managed state, but the Runner still enables the tracker, which sends only the new items.
- **Quote:** "the request body contains **only the tool output**"
- **Auto check:** W (a `tool` message must follow an assistant message with `tool_calls`).

### 40. openai/openai-agents-python#5415
- **URL:** https://github.com/openai/openai-agents-python/issues/5415
- **Title:** OpenAIConversationsSession with a Chat Completions model fails on the second turn (regression since 0.19.0)
- **State / date:** closed (fix #5419 merged), 2026-10-26
- **Layers:** `OpenAIConversationsSession` (stored Responses items) → sanitiser → `Converter.items_to_messages` → Chat Completions model (also `LitellmModel`, `AnyLLMModel`)
- **Trigger:** second turn.
- **Symptom:** crash: `UserError: Unhandled item type or structure`.
- **Root cause:** the sanitiser strips `id` from stored assistant messages; the converter needs `id` to recognise the item and the leftover `status` key keeps it off the fallback path.
- **Quote:** "This worked in 0.18.0 and fails from 0.19.0 through current `main`."
- **Auto check:** C.

### 41. openai/openai-agents-python#237
- **URL:** https://github.com/openai/openai-agents-python/issues/237
- **Title:** invalid_request_error when using "chat_completions" with triage agent (gemini -> any other model)
- **State / date:** closed, 2025-03-19
- **Layers:** Agents SDK chat-completions mode: Gemini OpenAI-compatible endpoint (agent A) → handoff → Anthropic OpenAI-compatible endpoint (agent B)
- **Trigger:** handoff to a different provider with a tool call in history. Gemini → Gemini works with the same history.
- **Symptom:** 4xx: `tool_use.id: String should match pattern '^[a-zA-Z0-9_-]+$'`.
- **Root cause:** ids from the first provider come through as placeholders and end up as empty strings, which the first provider tolerates and the second rejects. Maintainer: "Non-OpenAI models often aren't fully compatible with OpenAIChatCompletionsModel even thought those platforms say they're compatible."
- **Quote:** "the fake ids are converted to empty strings afterwards"
- **Auto check:** W. Related, read: #569 (reasoning items from an o4-mini agent handed to a gpt-4.1 agent → 400).

---

## claude-code-router (musistudio/claude-code-router)

### 42. musistudio/claude-code-router#1629
- **URL:** https://github.com/musistudio/claude-code-router/issues/1629
- **Title:** Thinking blocks lost after first turn: response message_start.message.model doesn't match the client request model, so Claude Code strips history thinking blocks
- **State / date:** open; a commenter says 3.0.21 contains the fix. Created 2026-08-04. Body is in Chinese and states the diagnosis was produced by a model and then verified by applying the fix.
- **Layers:** Claude Code → CCR (rewrites `provider/model` to the bare model name) → Kimi / DashScope Anthropic-compatible endpoints
- **Trigger:** multi-turn; thinking disappears permanently from about the third request.
- **Symptom:** SILENT quality loss (thinking tokens drop to 0 or 1; no thinking blocks in later request histories).
- **Root cause:** the client only replays thinking blocks whose recorded `message.model` equals the model of the current request. The router changes the name on the way in and passes the upstream's name back unchanged.
- **Quote:** "response message_start.message.model doesn't match the client request model, so Claude Code strips history thinking blocks"
- **Auto check:** N in general; the specific invariant is "response model == requested model".

### 43. musistudio/claude-code-router#1397
- **URL:** https://github.com/musistudio/claude-code-router/issues/1397
- **Title:** Streaming reasoning transformer corrupts tool-call argument deltas for reasoning→tool_calls models (Qwen 3, etc.)
- **State / date:** open, 2026-05-17
- **Layers:** Claude Code → CCR `reasoning` transformer → llama.cpp `llama-server` / LM Studio (Qwen3)
- **Trigger:** streaming + reasoning followed by tool calls. 10 of 10 tool calls valid with the transformer off.
- **Symptom:** tool `input` empty or malformed at the client; validation errors such as `required parameter "command" is missing`.
- **Root cause (reporter):** written for the reasoning → text pattern. It increments `choices[0].index` after reasoning ends, and its "thinking complete" chunk copies the first tool-call delta, which is then emitted again. A commenter reproduces a similar symptom without this transformer, so the analysis may be incomplete.
- **Quote:** "The spread `...data.choices[0].delta` carries the original `tool_calls` *into* the thinking chunk."
- **Auto check:** S. Related, read: #1725 (Responses streaming puts a second reasoning segment's deltas on the wrong block index).

### 44. musistudio/claude-code-router#1615
- **URL:** https://github.com/musistudio/claude-code-router/issues/1615
- **Title:** Bug: Cross-protocol fallback skips body re-translation causing HTTP 400
- **State / date:** closed (fixed upstream in The-NeXT-AI/ai-gateway#27), 2026-07-31
- **Layers:** Claude Code → CCR fallback chain: `anthropic_messages` model → `openai_responses` model → `anthropic_messages` model
- **Trigger:** first model returns 429/5xx and the next model in the chain speaks another protocol.
- **Symptom:** 4xx on the fallback hop; the chain then lands on a third model and returns 200.
- **Root cause:** translation runs once for the first target; the retry sends the same body to the next target.
- **Quote:** "the fallback executor does not re-run protocol translation"
- **Auto check:** W on each fallback hop. Related, read: #1686 (thinking blocks in history make the first hop 400, and the fallback hides it: "everything "works" but silently never uses the requested model").

### 45. musistudio/claude-code-router#1057
- **URL:** https://github.com/musistudio/claude-code-router/issues/1057
- **Title:** (Chinese) 400 with Gemini 3 via OpenRouter: tool-call content block is missing `thought_signature`
- **State / date:** open, 2025-12-07
- **Layers:** Claude Code → CCR `openrouter` transformer → OpenRouter → Gemini 3
- **Trigger:** turn 2 after any tool call (Claude Code's `TodoWrite` is enough).
- **Symptom:** 4xx.
- **Root cause:** per a 2026-10 comment using a mock upstream: on the response hop CCR turns `reasoning_details` into a text-only thinking block and the encrypted entry is lost; the request hop then has nothing to send back.
- **Quote:** "Gemini models require OpenRouter reasoning details to be preserved in each request."
- **Auto check:** R. Related, read: #1400 (Kimi: `reasoning_content` not restored from thinking history → 400), #1643 (Anthropic `tool_result` not associated with the Responses `function_call` → "No tool output found").

---

## Also read, no full record

One line each. All were opened and read as described under Method.

- litellm#46202: `stream_chunk_builder` silently returns `tool_calls=[]` when `delta.tool_calls` is a single object; found by code reading, no provider known to send it.
- litellm#42005: Responses-to-Chat bridge loses native tool calls at about turn 5 and leaks reasoning as text on 1.98.0; a 151-case replay harness (PR #42129) passed on `main`, issue closed as already fixed, cause never pinned.
- litellm#37270: `reasoning_content: ""` dropped by a truthiness check on the Anthropic ↔ chat adapter; open.
- litellm#45546: Mistral transform strips replayed reasoning although Mistral's docs say to always replay it; fixed.
- litellm#43531: `modify_params` drops `thinking` after a thinking-less tool call on adaptive-thinking models, so nothing streams and intermediaries time out; closed.
- litellm#17246: Responses → chat streaming forwarded only `choices[0]`; tool calls on index 1 dropped when text + tool call; fixed.
- litellm#12616: `role: "assistant"` on every tool-call chunk; the OpenAI SDK accumulator concatenates it into `assistantassistant...`; fixed.
- litellm#40654: Responses-to-Chat bridge drops raw `reasoning_text`; open.
- litellm#14633: auto-router's `PreRoutingHookResponse.messages` typed `List[Dict[str, str]]`, fails once history has tool calls; closed stale.
- litellm#8961, #22878, #25877, #24533, #38926, #39796: read; root cause unclear, unconfirmed, or on the client side.
- langchain#32252 (null `choices` from a vLLM endpoint), #32679 (`convert_to_openai_messages` vs `responses/v1` blocks).
- vercel/ai#14722 (parser rejects a delta when `function.name` arrives in a later chunk; fixed), #6687 (`arguments: ""` for parameterless tools never executes; fixed), #14568 (tool schema lost toward GitHub Copilot), #16408 (reported as dropped text; turned out to be a non-serialisable tool output in the app).
- pydantic-ai#3113 (pydantic-ai → OpenAI chat → LiteLLM → Vertex → Claude; maintainer: "forces the data through a couple of leaky abstractions"), #11125 (HuggingFace adapter sends history tool calls without `arguments`; fixed), #12089 (Vercel AI Gateway `reasoning_details` not round-tripped; open, unprobed).
- openai-agents-python#5041 (late reasoning item reuses `output_index` 0), #5451 (streamed runs report `response_id` `__fake_id__`, which leaks into `previous_response_id`), #1935, #2155, #765 (thinking / ordering with LiteLLM + Anthropic / DeepSeek).
- claude-code-router#600 (duplicate tool calls, fixed in 1.0.39, no detail), #409 and anomalyco/opencode#1002 (OpenRouter "No endpoints found that support tool use": tool support depends on which upstream the router picks), #1238 (OpenRouter mandatory-reasoning endpoints reject the translated `reasoning: {enabled: false}`).

---

## Patterns

Counts are over the 45 full records unless stated. Record numbers in brackets.

**Trigger profile.** 27 of 45 need a previous assistant output in history before anything goes wrong [3-10, 14-19, 25, 28, 30, 31, 33, 35-37, 39-42, 45]. 18 need streaming [1-3, 7, 12, 13, 16, 17, 20-24, 29, 32, 37, 38, 43]. 20 involve reasoning/thinking state [5-10, 17-21, 25, 26, 28, 29, 33, 36, 42, 43, 45]. 6 need parallel or repeated tool calls [2, 3, 13, 14, 34, 38]. 6 need a fallback, handoff or re-route [19, 20, 27, 33, 41, 44].

**Symptom profile.** 23 are silent with a 200 [1-6, 12-14, 17, 18, 21-23, 26, 29, 32-35, 38, 42, 43]; 17 are a downstream 4xx/5xx [7-9, 15, 16, 19, 24, 25, 28, 30, 31, 36, 37, 39, 41, 44, 45]; 3 are crashes or lost availability inside the layer [20, 27, 40]; 2 are loops or pure cost [10, 11].

### P1. Reasoning state has three incompatible replay contracts, and gateways encode them as per-provider strip/back-fill tables (20 records)
- Must replay: DeepSeek V4, Kimi, Mistral, Gemini thought signatures, Anthropic signed thinking, OpenAI encrypted reasoning [5, 8, 17, 18, 25, 28, 36, 45].
- Must not replay, or not in that field: Groq, strict chat-completions schemas, the older DeepSeek R1 [7, 9, 8].
- Replay only to the issuer: signatures and encrypted items are bound to a deployment or model identity [19, 33, 42].
- A fix for one contract breaks another. [6] is a regression caused by the fix for [5]. [4] is a regression caused by a fix for real-Anthropic id validation. [8] and [25] show the contract changing between model versions with no client change.
- Agentic specificity: the field only matters on the turn after a tool call, which is every turn in an agent loop and no turn in a chat demo.

### P2. Output-to-input closure fails: a layer cannot consume its own previous output (10 records)
- [3, 7, 10, 15, 16, 25, 28, 31, 37, 40]. The response path adds, renames or reorders something (`index`, `reasoning_content`, an empty text block, a duplicate reasoning field, item order, a missing `id`) that the same layer's request path does not reverse.
- Single-turn tests pass by construction. In litellm#42005 the reporter notes single-turn checks passed 12 of 12 while the multi-turn loop failed at turn 5.
- This is the cheapest oracle in the set: no provider knowledge needed, only "response, appended as history, must be accepted and mean the same".

### P3. Stream and non-stream paths are separate implementations that disagree (18 streaming-only records)
- Tool-call index assumptions: all zero [3], only element 0 [2], missing [24, 38], changing mid-call [23].
- Event completeness: data present only in a terminal event [13, 17].
- Block lifecycle: double stop [1], wrong block type [21], synthetic empty block [16, 22], fragmented block [29], reused id [32].
- Ordering: stream order vs canonical order [37].
- Surprising: the exact corruption `{"a":1}{"b":2}` (parallel calls concatenated into one arguments string) appears independently in three code paths in two projects [2, 3, 38].

### P4. Tool-call identity is synthesised by adapters and then trusted (5 records on ids: 3, 4, 14, 34, 41)
- Ids invented from the function name [14], replaced [3, related #46543], rewritten by a sanitiser [4], left empty [41], or duplicated by the model and used as a dict key [34].
- Consequences are the most dangerous in the set: wrong tool executed [34], tool executed twice [1], result bound to the wrong call [14].
- [4] is the one I did not expect: an id is prompt content for models whose chat template renders it, so normalising ids changes what the model reads and it stops calling tools.

### P5. One bug, many paths: fixes land on one translation path and the sibling path keeps the bug (6 records)
- [16] (fix existed on the chat → Bedrock path only), [18] (earlier fix covered a sibling adapter), [2] (earlier fix covered one-call-per-chunk), [11] (same boundary crossed in three places), [5] (two paths, two different bugs), [37 → #5342].
- LiteLLM alone can serve one `/v1/messages` request through native pass-through, the chat adapter, the Responses adapter, or chat → Responses bridge, each with stream and non-stream variants. [18] traverses three translations in one request.

### P6. Fallback, handoff and load balancing replay provider-tainted history to a different issuer (6 records)
- Provider-specific artefacts stay in the request: `cache_control` [27], signed or foreign thinking [33], encrypted reasoning [19], id formats [41], the whole wire protocol [44].
- The resilience mechanism hides the bug. In [19] retries eventually reach the right deployment. In [44] and related CCR#1686 the chain returns 200 from a model the user did not ask for.
- [20] shows the decision "may I fall back mid-stream" is itself wrong in both directions depending on whether reasoning or tool-call deltas count as delivered output.

### P7. Failures are laundered into well-formed successes (about half of all records are silent)
- Error finish reasons mapped to `stop`/`end_turn` [22]; tool call delivered with `stop` [12]; already-executed server tool presented as pending work [11]; thinking silently switched off with one log line [17].
- Errors that do surface are deferred or mislabelled: one turn late [3], a provider 4xx reported as a 500 connection error [3, 15].
- Agentic specificity: an agent loop interprets `end_turn` with empty content as "done" [21, 22] and `tool_calls` as "work to do" [11], so a mapping bug becomes a halted or runaway agent, not a visible error.

### P8. `api.openai.com` is lenient; "OpenAI-compatible" backends are strict in different places (6 records)
- Latent against OpenAI, exposed by DashScope [30], Bedrock [16, 31], Azure-hosted strict validation [9], Cohere [15], Anthropic's id pattern [41], Z.ai [related #43848].
- A recurring sub-class is the empty-value equivalence `""` / `null` / `[]` / absent: [16, 29, 31], plus #43848, #37270 and vercel/ai#6687 from the also-read list.

### P9. The gateway breaks a client-side heuristic it does not know exists
- Claude Code drops history thinking when the recorded model name differs from the request's [42]; it treats each `content_block_stop` as a finished block [1]; the Anthropic SDK drops a `thinking_delta` inside a text block [21]; the OpenAI SDK accumulator concatenates `role` [#12616].
- Neither side is wrong by its own spec. These cannot be found by testing either component alone.

### P10. What simple oracles would cover
My assignment of one primary check per record: S 11, W 12, C 7, R 5, G 3, none obvious 7.
- 38 of 45 are reachable by five generic checks that need no model in the loop (recorded or mock upstream is enough). Several reporters already work this way: recorded-stream replay tools are cited in litellm#46543 and openai-agents#6114, a canary string in [6], Hypothesis property tests for history repair were added in pydantic-ai (PR #11129, linked from #11125), and a 151-case replay harness in litellm (PR #42129).
- The 7 without an obvious check [4, 19, 20, 22, 33, 35, 42] are the ones where the request is valid for the target dialect and the damage is to what the model reads or to routing: id rewriting, issuer affinity, mid-stream fallback, error laundering, style contamination, duplicated history, model-name gating.
- W is the weakest of the five in practice: 2 of its 12 [8, 36] need a per-model contract that changes over time.
