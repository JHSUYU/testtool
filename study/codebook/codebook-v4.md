# Codebook v4 (2026-11-25): conversation-level defects

Unit: one GitHub issue. Scope of the study: defects that exist because an LLM agent's work is a **conversation** that
is stored, re-sent, translated, re-rendered, compacted, resumed, or handed between agents and models — as opposed to
defects of a single request/response. One code per dimension. Use `unclear` when the text does not say.

The chain: user/host app -> agent framework (session store, orchestration, sub-agents) -> SDK / gateway (request
building, protocol translation, routing, fallback) -> serving frontend (normalisation, chat template, parsers) -> model.

## A. scope

| code | meaning |
|---|---|
| `in` | a correctness defect (actual or plausible) whose trigger or effect involves conversation state across more than one model call: earlier turns, stored history, a second agent, a second model/provider, a resumed or compacted session |
| `out-single` | a defect of one request/response with no dependence on earlier turns or other agents |
| `out-feature` | feature request, question, documentation, refactor |
| `out-other` | UI/UX only, billing, auth, installation, performance without wrong behaviour, anything unrelated |
| `unclear` | not enough text |

If not `in`, set all other dimensions to null.

## B. situation — what about the conversation is needed to trigger it (pick the most specific)

`subagent` (a parent agent delegates to a child / agent-as-tool; result returns to the parent) |
`handoff` (control or the whole conversation moves to another agent; multi-agent teams, swarms, group chat) |
`compaction` (history is summarised, trimmed, truncated, pruned, or context is edited to fit a window) |
`resume` (a session is persisted and later reloaded, forked, rewound, checkpointed, or continued in another process) |
`model-switch` (the model, provider, endpoint or API changes within one conversation: fallback, routing, user switch, different model for a sub-task) |
`retry` (a request or tool is retried, continued or re-issued after an error, timeout, interruption or cancel) |
`parallel` (several tool calls / tool results / agents in one step: ordering, pairing, concurrency) |
`long-context` (it only shows after many turns or large history: overflow, limits, token accounting, growth) |
`replay` (plain multi-turn: an earlier turn is simply sent back and mishandled; none of the above applies) |
`other` | `unclear`

## C. state_item — which piece of conversation state is mishandled

`reasoning` (thinking / reasoning blocks, signatures, encrypted reasoning, reasoning ids) |
`tool-pairing` (the link between tool calls and tool results: ids, order, missing or orphan results, counts) |
`tool-arguments` (the arguments of an earlier call as stored or re-sent) |
`tool-result` (the content of a tool result: shape, size, images, errors) |
`instructions` (system / developer messages, their number and position, agent instructions) |
`roles-order` (message roles and ordering: alternation, consecutive same-role turns, empty turns) |
`identity` (which agent or model said or should do what: attribution, wrong agent runs, wrong model used) |
`whole-history` (history lost, duplicated, reset, leaked to another agent or session) |
`accounting` (token counts, context-window estimates, cost, limits) |
`control` (the loop itself: who runs next, premature stop, endless loop, stuck/blocked state) |
`provider-fields` (provider-specific or protocol-specific fields and ids carried in history) |
`other` | `unclear`

## D. hop — where the state goes wrong (first place the text supports)

`store` (the framework/app persists or reconstructs history wrongly) |
`orchestrate` (the framework's control logic between agents or steps) |
`serialize` (the client/SDK builds the next request wrongly from correct state) |
`translate` (a gateway or adapter converts between APIs / providers wrongly) |
`server-accept` (the serving side rejects a history that a correct client may send) |
`server-render` (the serving side renders or interprets history wrongly: template, normalisation, parsing that depends on history) |
`model` (the model itself degrades or imitates; no software defect identified) |
`unclear`

## E. effect

`wedge` (the conversation can no longer continue: every later request fails, session unusable, must restart) |
`reject-once` (one request fails; retry or next turn works) |
`silent-corruption` (the model receives a wrong history or instructions; no error) |
`wrong-action` (a tool or agent action is executed that should not be, twice, with wrong input, or by the wrong agent) |
`lost-work` (results, answers, progress or context are lost) |
`loop` (endless or runaway loop, repeated calls, hang, stuck waiting) |
`cost` (extra requests, tokens or time without wrong output) |
`crash` (client or server process fails) |
`other` | `unclear`

## F. loud

`silent` (no error is shown to the user or the caller at the time the damage happens) | `loud` (an error is visible)

## G. onset — when it first shows

`second-turn` | `after-event` (right after a compaction, resume, switch, error, handoff …) | `after-many` (only in long sessions) | `first` | `unclear`

## H. provider_dependent

`yes` (it needs a particular provider's or backend's strictness, field, or format: works on one, fails on another) | `no` | `unclear`

## I. scripted

Could a test reproduce it deterministically by scripting what the model outputs on each call and what operations
the client performs (send next turn, compact, resume, hand off, switch backend, inject an error)? `yes` | `no`
(needs real sampling, timing/races, UI, load) | `unclear`

## J. invariant — which conversation invariant is broken (the first that fits)

`accept` (a history the system itself produced is rejected later) |
`log` (the stored/re-sent history is not the log of what was said: something dropped, altered, duplicated, reordered, unpaired) |
`render` (what the request contains does not reach the model as sent) |
`append-only` (earlier turns are rewritten so the model's next prompt does not extend its previous one; cache breaks) |
`exactly-once` (a tool call or agent step is executed twice, never, or without having been requested) |
`delegation` (task not delivered to the child, child's result not delivered to the parent, child failure reported as success, contexts mixed) |
`termination` (the turn does not end with the model's final answer: premature stop, loop, stuck) |
`isolation` (state leaks between agents, sessions or models) |
`none-of-these` | `unclear`

## Output format

JSON list, one object per record, keys exactly:
`id, scope, situation, state_item, hop, effect, loud, onset, provider_dependent, scripted, invariant, note`
(`note`: at most 18 words, the mechanism in plain words).
