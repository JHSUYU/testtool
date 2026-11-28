# Coding summary: agent -> gateway/SDK -> serving-frontend failure records

Total coded: **N = 185** full records vllm-frontend.md 45, other-frontends.md 45, gateway-sdk.md 45, agent-frameworks.md 50. PRs: 6. One issue appears twice (openai-agents-python#4727: gateway-sdk 37 and agent-frameworks 9), coded identically, so 184 distinct issues.

Coded from record text only (Patterns sections not used as evidence). Preliminary, single coder.

## 1. Per-dimension counts

### location
| value | n | % of 185 |
|---|---:|---:|
| single-layer | 59 | 31.9% |
| interaction | 119 | 64.3% |
| unclear | 7 | 3.8% |

### boundary
| value | n | % of 185 |
|---|---:|---:|
| framework<->gateway/sdk | 4 | 2.2% |
| client/gateway<->frontend-request | 55 | 29.7% |
| frontend-response<->client | 17 | 9.2% |
| template<->parser | 9 | 4.9% |
| model-output<->parser | 13 | 7.0% |
| agent<->agent | 17 | 9.2% |
| other | 4 | 2.2% |
| null | 66 | 35.7% |

### needs_multi_turn
| value | n | % of 185 |
|---|---:|---:|
| true | 112 | 60.5% |
| false | 68 | 36.8% |
| unclear | 5 | 2.7% |

### needs_model_behaviour
| value | n | % of 185 |
|---|---:|---:|
| none | 92 | 49.7% |
| parallel-calls | 11 | 5.9% |
| reasoning/thinking | 38 | 20.5% |
| text-plus-call | 5 | 2.7% |
| special-chars/in-band-markup-in-args | 10 | 5.4% |
| empty/zero-arg/null-args | 1 | 0.5% |
| malformed-or-unexpected-format | 12 | 6.5% |
| long-output/truncation | 5 | 2.7% |
| other | 7 | 3.8% |
| unclear | 4 | 2.2% |

### needs_fault
| value | n | % of 185 |
|---|---:|---:|
| true | 26 | 14.1% |
| false | 159 | 85.9% |
| unclear | 0 | 0.0% |

### needs_streaming
| value | n | % of 185 |
|---|---:|---:|
| stream-only | 40 | 21.6% |
| nonstream-only | 3 | 1.6% |
| both/either | 100 | 54.1% |
| unclear | 42 | 22.7% |

### needs_second_model
| value | n | % of 185 |
|---|---:|---:|
| true | 13 | 7.0% |
| false | 172 | 93.0% |

### impact
| value | n | % of 185 |
|---|---:|---:|
| silent-wrong-action | 9 | 4.9% |
| silent-data-loss | 81 | 43.8% |
| session-poisoned | 26 | 14.1% |
| single-request-error | 58 | 31.4% |
| hang-or-loop | 6 | 3.2% |
| crash | 2 | 1.1% |
| other | 3 | 1.6% |
| unclear | 0 | 0.0% |

### per file (location / silent share)
| file | n | single-layer | interaction | unclear | multi-turn | silent impact |
|---|---:|---:|---:|---:|---:|---:|
| vllm-frontend.md | 45 | 14 | 27 | 4 | 22 | 29 |
| other-frontends.md | 45 | 9 | 33 | 3 | 23 | 27 |
| gateway-sdk.md | 45 | 17 | 28 | 0 | 26 | 25 |
| agent-frameworks.md | 50 | 19 | 31 | 0 | 41 | 9 |

## 2. Cross-tabs

### (a) location x impact
| location | silent-wrong-action | silent-data-loss | session-poisoned | single-request-error | hang-or-loop | crash | other | total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| single-layer | 3 | 28 | 8 | 17 | 3 | 0 | 0 | 59 |
| interaction | 5 | 51 | 17 | 40 | 3 | 1 | 2 | 119 |
| unclear | 1 | 2 | 1 | 1 | 0 | 1 | 1 | 7 |
| total | 9 | 81 | 26 | 58 | 6 | 2 | 3 | 185 |

Silent share by location: single-layer 31 (52.5%); interaction 56 (47.1%); unclear 3 (42.9%)

### (b) boundary, among location == interaction (n = 119)
| boundary | n | % of interaction | of which silent | of which multi-turn |
|---|---:|---:|---:|---:|
| framework<->gateway/sdk | 4 | 3.4% | 3 | 3 |
| client/gateway<->frontend-request | 55 | 46.2% | 21 | 48 |
| frontend-response<->client | 17 | 14.3% | 11 | 6 |
| template<->parser | 9 | 7.6% | 7 | 7 |
| model-output<->parser | 13 | 10.9% | 9 | 1 |
| agent<->agent | 17 | 14.3% | 3 | 12 |
| other | 4 | 3.4% | 2 | 1 |

### (c) trigger requirements (share of all 185)
| requirement | n | % |
|---|---:|---:|
| needs multi-turn (true) | 112 | 60.5% |
| needs a specific model behaviour (not none, not unclear) | 89 | 48.1% |
| ... counting the 4 'unclear' as non-none too | 93 | 50.3% |
| needs a fault | 26 | 14.1% |
| stream-only | 40 | 21.6% |
| needs a second model | 13 | 7.0% |
| **at least one of {multi-turn, specific model behaviour, fault, second model}** | 159 | 85.9% |
| none of the four (plain single request, ordinary output, no fault, one model) | 26 | 14.1% |
| ... of those, with an 'unclear' on multi-turn or model behaviour | 3 | 1.6% |
| at least one of the four, or stream-only | 170 | 91.9% |

How many of the four conditions a record needs: 0: 26, 1: 83, 2: 71, 3: 5

Same shares within interaction / single-layer records:
| subset | n | multi-turn | specific model behaviour | fault | stream-only | second model | >=1 of four |
|---|---:|---:|---:|---:|---:|---:|---:|
| single-layer | 59 | 31 (52.5%) | 28 (47.5%) | 16 (27.1%) | 21 (35.6%) | 0 (0.0%) | 52 (88.1%) |
| interaction | 119 | 78 (65.5%) | 57 (47.9%) | 10 (8.4%) | 17 (14.3%) | 13 (10.9%) | 103 (86.6%) |
| unclear | 7 | 3 (42.9%) | 4 (57.1%) | 0 (0.0%) | 2 (28.6%) | 0 (0.0%) | 4 (57.1%) |

### (d) silent vs loud impact
| class | n | % |
|---|---:|---:|
| silent (silent-wrong-action 9 + silent-data-loss 81) | 90 | 48.6% |
| loud error (single-request-error 58 + session-poisoned 26 + crash 2) | 86 | 46.5% |
| hang-or-loop | 6 | 3.2% |
| other | 3 | 1.6% |
| all non-silent (loud + hang-or-loop + other) | 95 | 51.4% |

session-poisoned is coded only where the record states persistence: 26 (14.1%). A further 20 single-request-error records are history-tied and deterministic (note says 'likely persists'), so the upper bound is 46 (24.9%).
Multi-turn x silent: of the 112 multi-turn records, 42 are silent; of the 73 others, 48 are silent.

## 3. Coding rules that drive the numbers

- **location.** single-layer = one component is wrong on ordinary input or against the common documented contract, fix is local (includes a framework that manufactures an orphan tool result, a gateway that leaks its own internal field, intra-frontend serializer/parser/engine-chunking bugs). interaction = the failure needs something specific about another layer: a client-specific history shape, a backend/template/model-specific rule, model text outside the parser's assumed format, render-vs-parse asymmetry, or history crossing models/agents. unclear = root cause disputed or unconfirmed.
- **Sensitivity of location.** 21 single-layer codes only fail when a counterpart rejects or misreads the output (self-inflicted invalid history, strict-backend-only rejections); 10 interaction codes have both sides inside one product (server code vs vendor template; one framework's delegation/compaction/fallback). Interaction share is 119/185 = 64.3% as coded; range 58.9% to 75.7% if those are flipped.
- **boundary.** 'frontend' is read as 'serving backend or provider API' in the gateway and framework files. Request-side mis-rendering inside a frontend (server normalization vs vendor template) is filed under client/gateway<->frontend-request.
- **needs_multi_turn.** true only if the first response is fine or harmless and the failure needs replayed history (or accumulated history for trimming/overflow records). Corruption already visible in the first response is false even if an error follows one turn later.
- **needs_model_behaviour.** a plain single tool call counts as 'none'. 'special-chars/in-band-markup-in-args' is also used when the markup is in content or reasoning (noted). Truncated output is coded 'long-output/truncation' and also needs_fault = true.
- **needs_fault.** true for max_tokens/context overflow, upstream/tool/sub-agent errors, cancel, restart, max_turns exit. Not counted as faults: concurrent load, client-side trimming or compaction as normal operation, timing races, validation retries, load balancing.
- **needs_streaming.** 'both/either' when the record says so or the defect is on the request/history side (before generation); 'unclear' when the defect is on the response side and the record does not state the mode.
- **impact.** one code per record, by the symptom the record leads with. Silent prompt corruption that shows up as quality loss is silent-data-loss. Malformed or lost tool calls are silent-data-loss; silent-wrong-action is kept for calls that execute wrongly (wrong args, phantom call, double execution). Request-level exceptions and aborted streams are single-request-error; crash is only a dead server process.

## 4. 'unclear' assigned

| dimension | unclear |
|---|---:|
| location | 7 |
| needs_multi_turn | 5 |
| needs_model_behaviour | 4 |
| needs_fault | 0 |
| needs_streaming | 42 |
| impact | 0 |
| total cells | 58 |

Records with a note: 159 of 185.
