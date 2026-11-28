# Codebook v3 (2026-11-25)

One record per issue (or per fix commit). Every dimension takes exactly one code from its list.
When the text does not say, use `unclear`; do not guess from the title alone when the body contradicts it.

**Chain under study.** agent framework -> SDK / gateway -> serving frontend -> (engine).
The *serving frontend* is everything between the HTTP request and the token stream: chat-template rendering,
request normalisation, tokenisation of the prompt and detokenisation of the output, tool-call parser, reasoning
parser, the `tool_choice` / structured-output path, streaming assembly (SSE deltas, `finish_reason`, usage), and
protocol adapters (Chat Completions, Responses, Anthropic Messages).
The engine (sampling, KV cache, kernels, scheduling, quantisation, performance, memory, GPU, model loading) is OUT.

## A. scope

| code | meaning |
|---|---|
| `in` | a correctness defect, actual or plausibly real, located in the chain above (including a client that mishandles what the serving side returns, or sends history the serving side mis-renders) |
| `out-feature` | feature request, refactor, RFC, question about how to do something, documentation |
| `out-engine` | engine / performance / memory / loading / installation / hardware / multimodal encoder / embeddings / audio |
| `out-notbug` | user error, wrong flag, expected behaviour, or the report is about the quality of the model's answer with no software defect |
| `out-other` | UI, CLI, billing, cloud-provider-only behaviour, anything else unrelated to the chain |
| `unclear` | not enough text to decide |

If scope is not `in`, set every other dimension to `null` and stop.

## B. component (where the defect is, best supported by the text)

`chat-template` (Jinja template or built-in renderer produces a wrong prompt) |
`request-normalisation` (server code that prepares messages/tools before the template: content parts, tool-call
arguments, system-message merging, schema conversion) |
`tool-parser` (extraction of tool calls from model output) |
`reasoning-parser` (separation of reasoning / thinking from content) |
`constrained-path` (the `tool_choice=required|named`, `response_format`, grammar / structured-output path, including
its interaction with parsers) |
`stream-assembly` (generic streaming code: delta construction, indices, `finish_reason`, usage, SSE framing; use
`tool-parser` / `reasoning-parser` instead when the bug is inside a parser's streaming method) |
`detokenisation` (special tokens skipped or kept, stop strings, incremental detokeniser) |
`protocol-adapter` (Responses, Anthropic Messages, or other non-Chat-Completions endpoint translation) |
`client` (SDK, gateway or agent framework) |
`model` (the weights emit a wrong format; no software defect identified) |
`unclear`

## C. symptom (what the reporter observes first)

`call-lost` (a tool call the model made is not returned as a tool call: dropped, or left as raw text in content) |
`call-wrong` (a tool call is returned with a wrong name or arguments, duplicated, merged, or invented) |
`content-wrong` (answer text lost, truncated, garbled, or markup / special tokens leaked into it) |
`reasoning-wrong` (reasoning shown as content, content shown as reasoning, or reasoning lost) |
`prompt-wrong` (the rendered prompt is wrong; the model then behaves badly) |
`metadata-wrong` (`finish_reason`, usage, ids, indices, roles) |
`reject` (a valid request is refused with 4xx or a validation / template error) |
`crash` (5xx, unhandled exception, process dies) |
`hang` (stream never ends, infinite loop) |
`other`

## D. loud

`silent` = the response looks successful (HTTP 200, no exception) but carries wrong data.
`loud` = an error, exception, crash or hang is visible to the caller.

## E. trigger_output (what the model output must look like for the bug to show; `none` for request-side bugs)

`none` | `plain-call` (one ordinary tool call) | `multi-call` (parallel or repeated calls) |
`text+call` (text before / after / between calls) | `reasoning` (output contains reasoning, with or without a call) |
`delimiter-in-data` (argument or answer text contains the format's own markers, quotes, braces, special tokens) |
`arg-shape` (argument types or structure: nested objects, arrays, numbers, null, empty arguments, unicode, long strings) |
`format-variant` (the model emits a legitimate or near-legitimate variant the parser does not expect: whitespace,
ordering, missing or extra tag, a newer model version's format) |
`truncated-or-empty` (cut by `max_tokens` / stop, or empty output) | `plain-text` (no call, no reasoning) | `unclear`

## F. trigger_request (primary request-side condition)

`plain` (an ordinary request with tools or not; nothing special) |
`constraint` (`tool_choice=required|named|none`, `response_format`, `strict`, grammar) |
`thinking-flag` (`enable_thinking`, `reasoning_effort`, `chat_template_kwargs`, thinking budget) |
`tool-schema` (a particular tool definition: no parameters, nested / `anyOf` schema, many tools, special names) |
`history` (needs earlier turns in the request: assistant tool calls, tool results, reasoning, several system messages) |
`content-shape` (content as list of parts, `null` content, images plus tools, unusual roles) |
`other-flag` (`max_tokens`, `stop`, `stream_options`, `n`, `logprobs`, `skip_special_tokens`, `continue_final_message` ...) |
`unclear`

## G. delivery

`stream-only` | `nonstream-only` | `both` | `unclear`.
Request-side bugs (the prompt is wrong) are `both`. Use `unclear` for response-side bugs when the mode is not stated.

## H. chunk_dependent

`true` if the text says the failure depends on how tokens are grouped into deltas, on a marker being split across
chunks, on several tokens arriving in one step, or on timing / load affecting chunking. Else `false`.

## I. root_pattern (why the code is wrong; decide in this order, first match wins)

1. `end-of-stream` — wrong handling of the *end* of generation: truncated or unterminated output treated as complete,
   last buffered piece never flushed, finalisation appends or drops data, `finish_reason` computed wrongly.
2. `in-band` — markers and data share one channel and the code cannot tell them apart: a delimiter, quote, brace or
   special token inside an argument or answer is taken for structure (or the reverse).
3. `incremental-state` — streaming-only state bug: buffer / cursor / index / "already sent" bookkeeping across deltas,
   marker split across chunks, partial-JSON diffing.
4. `path-divergence` — the logic exists and is right on one path and is missing or different on a sibling path:
   stream vs non-stream, Chat vs Responses vs Anthropic, `auto` vs `required`, one parser fixed but its copy not.
5. `composition` — two features are each right alone and wrong together: reasoning x tool parser,
   tool parser x structured output, thinking flag x template, parallel calls x streaming indices.
6. `lossy-conversion` — a value changes while being converted: JSON re-serialisation, schema-driven casting,
   escaping / unicode, whitespace stripping, number precision, argument string <-> object.
7. `format-drift` — the parser or template assumes a format the model (or its newer version / official template) does
   not use: tag names, whitespace, ordering, optional parts.
8. `template-logic` — the template or renderer mishandles a message shape (role order, missing field, content parts).
9. `validation` — API schema / type validation is too strict or too loose, or a field is missing from the response.
10. `client-assumption` — the client assumes behaviour specific to one provider (ids, field presence, ordering,
    `reasoning_content` naming, argument string always valid JSON, ignoring `finish_reason`).
11. `other` / `unclear`.

## J. scripted

Could the failure be reproduced deterministically by a test that controls only (the request, the exact text the
model outputs, how that text is cut into chunks, where it is truncated)? `yes` | `no` (needs concurrency, load,
real sampling randomness, engine state, hardware) | `unclear`.

## K. needs_history

`true` only if the first response of a conversation is fine and the failure needs earlier turns replayed in the
request. Corruption already visible in the first response is `false`.

## L. sibling

`true` if the text itself says the same defect exists or was fixed in another parser / model / endpoint / path
("same as #123 for hermes", "the non-streaming path already does this", "ported from the X fix"). Else `false`.

## M. family, parser

`family`: lower-case model family named in the report (`qwen3`, `gemma4`, `gpt-oss`, `deepseek`, `glm`, `kimi`,
`minimax`, `mistral`, `llama`, `granite`, `hermes`, ...) or `none`.
`parser`: the parser / template / detector component named (`hermes`, `qwen3_coder`, `harmony`, ...) or `none`.

## N. blame (client-repository issues only; else null)

Where the fix belongs according to the text: `serving` | `client` | `contract` (each side's behaviour is defensible;
the interface is under-specified) | `model` | `unclear`.

## Fix commits: extra dimensions

- `locality`: `one-parser` (source change confined to one model-specific parser / template / renderer) |
  `shared` (code used by several parsers or by all requests) | `several-parsers` (the same change applied to more
  than one model-specific file) | `client` | `unclear`.
- `kind`: `fix` (corrects wrong behaviour) | `not-fix` (feature, refactor, performance, test-only, docs; then all other
  dimensions are null).

## Output format

A JSON list, one object per record, keys exactly:
`id, scope, component, symptom, loud, trigger_output, trigger_request, delivery, chunk_dependent, root_pattern,
scripted, needs_history, sibling, family, parser, blame, note` (issues) — `note` is at most 15 words.
Fix commits add `kind, locality` and drop `blame`.
