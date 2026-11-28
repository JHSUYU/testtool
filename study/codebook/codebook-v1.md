# Codebook (one code per dimension per record)

Chain under study: agent framework -> SDK / gateway -> serving frontend (chat template rendering, tokenisation,
tool-call parser, reasoning parser, streaming/SSE, API schema) -> engine. The engine (sampling, KV cache, kernels,
scheduling, quantization, performance) is OUT of scope.

- **location**: `single-layer` | `interaction` | `unclear`
  - single-layer = one component is wrong on ordinary input or against the common documented contract; fix is local.
  - interaction = the failure needs something specific about another layer: a client-specific history shape, a
    backend/template/model-specific rule, model text outside the parser's assumed format, render-vs-parse asymmetry,
    or history crossing models/agents.
- **boundary** (only if interaction, else null): `framework<->gateway/sdk` | `client/gateway<->frontend-request` |
  `frontend-response<->client` | `template<->parser` | `model-output<->parser` | `agent<->agent` | `other`
  - request-side mis-rendering inside a frontend (server normalisation vs vendor template) goes under client/gateway<->frontend-request.
- **needs_multi_turn**: true | false | "unclear". true only if the first response is fine/harmless and the failure
  needs replayed or accumulated history. Corruption already visible in the first response is false.
- **needs_model_behaviour**: `none` (a plain single tool call or plain text counts as none) | `parallel-calls` |
  `reasoning/thinking` | `text-plus-call` | `special-chars/in-band-markup-in-args` | `empty/zero-arg/null-args` |
  `malformed-or-unexpected-format` | `long-output/truncation` | `other` | `unclear`
- **needs_fault**: true | false. true for max_tokens/context overflow, upstream/tool/sub-agent errors, cancel,
  restart, max_turns exit. NOT faults: concurrent load, client-side trimming as normal operation, races, retries.
- **needs_streaming**: `stream-only` | `nonstream-only` | `both/either` | `unclear`. Use both/either when the record
  says so or when the defect is on the request/history side. unclear when response-side and the mode is not stated.
- **needs_second_model**: true | false (a second model/provider/deployment is needed to trigger).
- **impact**: `silent-wrong-action` (a call executes wrongly: wrong args, phantom call, double execution) |
  `silent-data-loss` (content/reasoning/tool calls lost or prompt silently corrupted, no error) |
  `session-poisoned` (every later request of the conversation fails; only if persistence is stated) |
  `single-request-error` | `hang-or-loop` | `crash` (server process dies) | `other` | `unclear`
- **note**: <= 15 words, optional.
