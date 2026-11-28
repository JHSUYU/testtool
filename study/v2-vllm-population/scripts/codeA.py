import json, sys, collections
SRC = '/bulk/agent-serving/issues2/raw/batchA.json'
OUT = '/bulk/agent-serving/issues2/codedA.json'
refs = [x['ref'] for x in json.load(open(SRC))]

SL, IX, UN = 'single-layer', 'interaction', 'unclear'
B_REQ, B_TP, B_MP, B_OT = 'client/gateway<->frontend-request', 'template<->parser', 'model-output<->parser', 'other'
SO, NS, BE = 'stream-only', 'nonstream-only', 'both/either'
SWA, SDL, SRE, HANG, OTH = 'silent-wrong-action', 'silent-data-loss', 'single-request-error', 'hang-or-loop', 'other'
RT, MAL, TRUNC, TPC, EMP = 'reasoning/thinking', 'malformed-or-unexpected-format', 'long-output/truncation', 'text-plus-call', 'empty/zero-arg/null-args'

IN = {}
def I(n, component, model, client, trigger, location, boundary, mb, stream, impact, note='', mt=False, fault=False, second=False):
    IN['vllm#%d' % n] = dict(in_scope=True, location=location, boundary=boundary, needs_multi_turn=mt,
        needs_model_behaviour=mb, needs_fault=fault, needs_streaming=stream, needs_second_model=second,
        impact=impact, note=note, component=component, model_family=model, client=client, trigger=trigger)
OUTS = {}
def O(n, why): OUTS['vllm#%d' % n] = why

I(44906, 'tool parser: kimi_k2', 'Kimi K2.6', 'curl',
  'tools plus explicit tool_choice, reasoning on; returned arguments hold the whole raw tool-call markup with spaces between special tokens',
  UN, None, 'none', UN, SWA, 'intermittent; eagle3 spec decoding on; disappears without tool_choice')
I(63983, 'tool parser: functiongemma', 'FunctionGemma', None,
  'model emits call with bare non-string args (number, bool, array, object) not wrapped in <escape>; parser keeps only string args',
  IX, B_TP, 'none', BE, SWA, 'parser regex disagrees with the format the chat template renders')
I(55080, 'tool_choice=none path', None, None,
  'tool_choice=none, non-streaming; model output is a <tool_call> JSON block; engine-based parser returns content=None and no calls',
  SL, None, 'none', NS, SDL, 'glm45, glm47, qwen3_coder, qwen3_xml, mistral, kimi_k2 and others')
I(43221, 'reasoning/tool parser handoff', 'Qwen3.5', None,
  'streaming; one multi-token delta holds last reasoning tokens + </think> + <tool_call>; reasoning tail dropped',
  SL, None, RT, SO, SDL, 'DelegatingParser.parse_delta overwrites reasoning delta; MTP makes multi-token deltas')
I(56263, 'tool parser: deepseek_v3', 'DeepSeek V3/R1', None,
  'model emits text, a tool call, then trailing text; non-streaming drops trailing text, streaming keeps it',
  SL, None, TPC, NS, SDL, 'hermes non-streaming truncates the same way; visible on /v1/messages')
I(45256, 'tool parser: qwen3_coder', None, None,
  'streaming with stream_interval>1; one delta contains </parameter></function></tool_call>; closing brace of arguments never emitted',
  SL, None, 'none', SO, SWA, 'accumulated arguments are invalid JSON; client json.loads fails')
I(55633, 'tool parser: qwen3_xml', 'Qwen3', None,
  'streaming; thinking block, then whitespace-only "\\n\\n", then first XML tool call; whitespace emitted as content delta',
  SL, None, RT, SO, OTH, 'spurious whitespace content before the tool call')
I(52594, 'reasoning parser: muse_glimmer', 'Muse Glimmer', 'curl',
  'response_format json_schema with reasoning parser, enable_in_reasoning=false, no tool channel opened; schema never enforced, 200 returned',
  IX, B_OT, RT, BE, OTH, 'parser reports reasoning end only on tool channel; grammar never starts')
I(47977, 'tool parser: streaming parser engine', None, None,
  'streaming; JSON-envelope tool-call format in a parser-engine config without arg_converter; envelope JSON structure leaks into arguments',
  SL, None, 'none', SO, SWA, 'body truncated to env block; coded from title only')
I(49379, 'reasoning parser: poolside_v1', 'Poolside Laguna-S-2.1', None,
  'server start with --reasoning-parser poolside_v1 and enable_thinking default; reasoning token-ID auto-initialisation fails',
  UN, None, 'none', BE, OTH, 'startup warning; reasoning parsing unavailable; thin report')
I(54017, 'request validation', 'Qwen3.8', 'curl',
  'plain user message with reasoning_effort="high" on a chat template that raises for unsupported values; 500 instead of 400',
  IX, B_REQ, 'none', BE, SRE, 'API schema allows 7 values; model templates accept subsets')
I(47027, 'structured output x reasoning plumbing', 'Qwen3.6', None,
  'thinking-on default template plus response_format json_schema; constrained output starts immediately, no thinking emitted',
  UN, None, RT, UN, OTH, 'borderline scope; grammar gating vs reasoning; reasoning parser maybe not configured')
I(54486, 'request normalisation', 'Qwen3', None,
  'server run with --chat-template-content-format openai on a string-content template; plain string user message; template concatenation error, 400',
  IX, B_REQ, 'none', BE, SRE, 'content normalised to list parts; template expects str')
I(47903, 'tool parser: hermes', 'Qwen3', 'python requests',
  'max_tokens cuts generation mid tool-call JSON; non-stream leaks raw <tool_call> text as content, stream emits call with partial arguments',
  SL, None, TRUNC, BE, SWA, 'stream: finish_reason=tool_calls with invalid JSON args; non-stream: length', fault=True)
I(48097, 'responses API', None, None,
  'POST /v1/responses with parallel_tool_calls: null; response model validation fails, 500',
  SL, None, 'none', BE, SRE, 'request schema accepts null, response schema does not')
I(41739, 'tool parser: kimi_k2', 'Kimi K2.6', None,
  'model emits tool call whose long arguments are structurally malformed JSON (missing closing brace); parser forwards raw string',
  IX, B_MP, MAL, UN, SWA, 'HTTP 200 with invalid JSON arguments; seen on long-content calls')
I(67985, 'tool parser: pythonic', None, None,
  "streaming pythonic call [func(param='value'...; partial text never judged valid, argument deltas withheld until call completes",
  SL, None, 'none', SO, OTH, 'no incremental argument streaming; pythonic, llama4, olmo3, lfm2 parsers')
I(46040, 'reasoning parser: glm45', 'GLM-5.2', None,
  'model emits <tool_call> XML before closing </think>; call absorbed into reasoning, no tool_calls returned',
  IX, B_MP, MAL, UN, SDL, 'intermittent; ROCm build; model output generally confused')
I(60342, 'tool parser: deepseek_v3', 'DeepSeek V3', None,
  'model emits tool call whose ```json arguments are pretty-printed over several lines; tools_called=True with empty tool_calls',
  SL, None, 'other', UN, SDL, 'regex lacks DOTALL; shown on non-streaming path only')
I(64038, 'derender endpoint', 'Qwen3', 'python requests',
  'POST /v1/chat/completions/derender with reasoning output and usage details; usage reasoning_tokens and cached_tokens come back null',
  SL, None, RT, BE, OTH, 'usage accounting fields missing vs coupled endpoint')
I(41691, 'reasoning parser: gemma4', 'Gemma 4', 'openai SDK',
  'streaming with --stream-interval 10; reasoning then answer; last few reasoning tokens before the boundary are missing',
  SL, None, RT, SO, SDL, 'fine with stream interval 1')
I(62051, 'tool parser: deepseek_v41', 'DeepSeek V4.1', None,
  'model emits DSML block without valid invoke, or max_tokens truncates mid-invoke; text dropped, or call emitted with empty/invalid args',
  IX, B_MP, MAL, BE, SWA, 'several sub-bugs; truncation rows need max_tokens; phantom call "WebF"; glm47 similar', fault=True)
I(49316, 'tool parser: kimi_k2', 'Kimi K2', None,
  'streaming; model emits arg value typed against schema ("3" for integer); non-stream coerces to 3, stream delivers "3"',
  SL, None, 'other', SO, SWA, 'stream/non-stream type divergence; needs schema-mistyped arg value')
I(54881, 'structured output x reasoning plumbing', 'Gemma 4', None,
  'enable_thinking=true plus response_format json_schema; reasoning empty, output starts with "{" and repeats',
  UN, None, RT, UN, OTH, 'version regression; borderline scope; repetition under grammar')
I(42021, 'reasoning/tool parser handoff', 'Qwen3.5', None,
  'enable_thinking=true with tools; model emits reasoning then XML tool call; call left in content, tool_calls empty',
  UN, None, RT, UN, SDL, 'non-stream response shown; fine with enable_thinking=false; vLLM 0.18')
I(62085, 'stop-string handling', 'DeepSeek V4.1', 'Claude Code',
  'request with stop sequence "</block>"; model writes that string inside reasoning; generation stops in thinking, empty text returned',
  IX, B_OT, RT, BE, SDL, 'stop strings matched in reasoning; breaks Claude Code auto-mode classifier on /v1/messages')
I(58640, 'tool parser: deepseek_v4', 'DeepSeek V4.1', None,
  'streaming; V4.1 model emits DSML tags with extra leading space; V4 parser fails to match, argument deltas never streamed',
  IX, B_MP, MAL, SO, SDL, 'newer model variant served with older-format parser')
I(59087, 'tool parser: mistral', 'Qwen2.5', None,
  'server started with --tool-call-parser mistral on tokenizer lacking [TOOL_CALLS]; any plain chat request returns 500',
  SL, None, 'none', BE, SRE, 'misconfiguration not rejected at startup; every chat request fails')
I(47907, 'tool parser: granite', 'Granite/GigaChat3', None,
  'streaming; entire tool-call message arrives in a single delta; streaming parser loses tool calls non-streaming parses',
  SL, None, 'none', SO, SDL, 'also gigachat3 and granite-20b-fc; char-by-char streaming works')
I(45449, 'tool parser: gemma4', 'Gemma 4', 'python requests',
  'streaming; zero-arg call where "{}" and closing <tool_call|> arrive in the same chunk after the name chunk; function.name missing',
  SL, None, EMP, SO, SDL, 'tool call delivered without a name; chunk-boundary dependent')
I(60865, 'tool parser: dots', None, None,
  'Responses API request with FunctionTool tools on dots parser gives AttributeError 500; request.tools=None drops valid calls',
  SL, None, 'none', BE, SRE, 'two defects; second silently drops calls when request.tools is None')
I(48095, 'tool_choice=required path', 'GLM-5.2', None,
  'forced tool_choice; model emits "<tool_call>" followed by JSON array of calls; left in content, tool_calls null, finish_reason=tool_calls',
  IX, B_MP, MAL, UN, SDL, 'body mostly truncated; works with tool_choice=auto; glm47 parser')
I(57935, 'batch chat endpoint', 'Qwen3', None,
  '/v1/chat/completions/batch with include_reasoning=false, logprobs=true, return_token_ids=true; reasoning recoverable from logprob tokens and token_ids',
  SL, None, RT, NS, OTH, 'hidden reasoning leaks through response metadata')
I(63309, 'tool parser: hermes', None, None,
  'streaming; model prose contains a literal <tool_call> marker with no call following; all content after the marker dropped',
  IX, B_MP, MAL, SO, SDL, 'no end-of-stream flush; non-streaming returns full text')
I(49981, 'tool_choice=required path', 'GLM-5.2', None,
  'tool_choice=required with enable_thinking=false and tools; model emits special tokens the JSON grammar rejects; 500 or indefinite hang',
  IX, B_OT, MAL, UN, HANG, 'borderline scope; MTP on; xgrammar FSM advance failure; also 500')
I(49865, 'reasoning parser: inkling', 'Inkling', None,
  'request with reasoning_effort none or minimal; literal <|end_message|> appears in output',
  SL, None, 'none', UN, OTH, 'special token leaks into output; thin report')
I(46042, 'reasoning parser: minimax_m3', 'MiniMax-M3', None,
  'streaming with thinking_mode enabled; <mm:think> markers and reasoning text emitted in delta.content, delta.reasoning never populated',
  SL, None, RT, SO, SDL, 'reasoning misrouted to content; earlier fix did not hold')
I(52083, 'chat template: DeepSeek V4', 'DeepSeek V4', None,
  'request without reasoning_effort to DSV4-Pro; encoder now injects the former max-effort reasoning blurb by default',
  SL, None, 'none', BE, OTH, 'silent prompt change after encoder update; more truncations')
I(42047, 'tool parser: gemma4', 'Gemma 4', 'openai SDK',
  'streaming; tool call with float args (108.2, 22.8); streamed arguments become 108.02 and 22.08',
  SL, None, 'none', SO, SWA, 'non-streaming and string args unaffected')
I(47137, 'tool parser: qwen3_coder', 'Qwen3.6', 'curl',
  'streaming; max_tokens or stop cuts generation inside <tool_call> opener before function name; buffered markup dropped, non-stream returns it as content',
  SL, None, TRUNC, SO, SDL, 'ParserEngine path; pending opener never flushed', fault=True)
I(41902, 'tool/reasoning parser: harmony', 'gpt-oss', 'httpx',
  'plain system+user chat, no tools; response has content=null and reasoning=null with completion_tokens>0, finish_reason=stop',
  UN, None, UN, UN, SDL, 'final-channel text dropped; trigger condition not identified')
I(49254, 'tool parser: gemma4', 'Gemma 4', None,
  'replayed agentic tool-use request; generated tokens visible in logprobs but content empty',
  UN, None, UN, UN, SDL, 'NVFP4 checkpoint with MTP; one replay request fails', mt='unclear')
I(56428, 'responses API', 'GLM-5.3', 'curl',
  'POST /v1/responses with include_reasoning=false and reasoning effort set; reasoning still returned',
  SL, None, RT, BE, OTH, 'flag honoured on chat/completions but not responses')
I(55195, 'reasoning parser: base thinking parser', None, None,
  'streaming; <think> and first reasoning token in same delta leaks marker; whole output in one delta (olmo3) drops content',
  SL, None, RT, SO, SDL, 'deepseek_r1, ernie45, holo2, step3p5 leak marker; olmo3 drops content')
I(47901, 'tool parser: xlam', 'xLAM/Hunyuan-A13B', None,
  'streaming; parallel calls where an earlier call has {} arguments; every later call has its arguments streamed as {}',
  SL, None, EMP, SO, SWA, 'needs parallel calls too; also hunyuan_a13b')
I(54616, 'request normalisation', 'Qwen3.8', None,
  'chat request with top-level reasoning_effort "low" or "medium"; value not forwarded to chat template, no effect',
  SL, None, 'none', BE, OTH, 'parameter silently ignored; chat_template_kwargs path works')
I(53745, 'strict tool calling / structural tag', 'Qwen3-Coder', None,
  'strict tools or tool_choice=required with qwen3 reasoning + qwen3_coder parsers; no structural tag attached; model emits wrong argument keys',
  SL, None, MAL, BE, SWA, 'regression; constraint silently a no-op when parsers share engine')
I(45866, 'reasoning parser: kimi_k2', 'Kimi K2.7', None,
  'streaming with --stream-interval 4; reasoning then tool call; boundary token ids outrun text; no tool_calls delta, finish_reason=stop',
  SL, None, RT, SO, SDL, 'tool call lost at reasoning-to-tool handoff')
I(63346, 'tool_choice=none path', 'gpt-oss', None,
  'streaming; tools set with tool_choice "none" (gpt-oss) or null (any parser); model emits tool call; stream returns tool_calls deltas',
  SL, None, 'none', SO, SWA, 'batch drops calls, stream keeps them with finish_reason=tool_calls')
I(48702, 'tool parser: streaming parser engine', None, None,
  'streaming; model emits quoted string for integer/boolean schema field mid-arguments; flush coercion breaks prefix, remaining args and "}" dropped',
  SL, None, 'other', SO, SWA, 'truncated invalid JSON args, no error or log')
I(69267, 'tool parser: inkling', 'Inkling 2', None,
  'streaming; single tool call with very long argument (~190k chars); per-delta full re-parse stalls API server and /health',
  SL, None, TRUNC, SO, HANG, 'quadratic parser cost on event loop; borderline scope (perf as liveness)')
I(50399, 'tool_choice=required path', 'GLM-5.2', None,
  'tool_choice=required with tools; tool_calls output continues until max tokens reached',
  UN, None, UN, UN, HANG, 'body truncated to env block; coded from title only')
I(52564, 'unknown', 'Qwen3.8', None, 'unstated',
  UN, None, UN, UN, UN, 'empty 200 response on tool-calling request; no detail', mt='unclear')

O(58155, 'sampling-parameter parity request, sampler side')
O(54928, 'speculative decoding changes greedy output, engine')
O(59273, 'engine sampler thinking-budget state bug')
O(45902, 'vague model tool-choice quality complaint')
O(50203, 'model decision loop in agent harness')
O(52027, 'plugin logging configuration, not request path')
O(47401, 'Docker image packaging, missing example file')
O(58145, 'frontend performance under load, not correctness')
O(59272, 'engine sampler thinking-budget logits-row bug')
O(43708, 'engine thinking-budget enforcement in sampler')
O(56868, 'quantized model long-decode degeneration')
O(47367, 'quantized model degenerate output')
O(44006, 'spec decoding x grammar FSM, engine')
O(44180, 'model load failure, CUDA kernel')
O(54114, 'model accuracy, engine/quantization')
O(46249, 'spec decoding x grammar FSM, engine')
O(47194, 'prefix cache x spec decoding, engine')
O(42548, 'benchmark script limitation, not serving bug')

out = []
for r in refs:
    assert (r in IN) != (r in OUTS), r
    out.append({'ref': r, **IN[r]} if r in IN else {'ref': r, 'in_scope': False, 'why_out': OUTS[r]})
assert not (set(IN) | set(OUTS)) - set(refs)
json.dump(out, open(OUT, 'w'), indent=1, ensure_ascii=False)

# validation
d = json.load(open(OUT))
V = dict(
 location={'single-layer', 'interaction', 'unclear'},
 boundary={None, 'framework<->gateway/sdk', 'client/gateway<->frontend-request', 'frontend-response<->client', 'template<->parser', 'model-output<->parser', 'agent<->agent', 'other'},
 needs_multi_turn={True, False, 'unclear'},
 needs_model_behaviour={'none', 'parallel-calls', 'reasoning/thinking', 'text-plus-call', 'special-chars/in-band-markup-in-args', 'empty/zero-arg/null-args', 'malformed-or-unexpected-format', 'long-output/truncation', 'other', 'unclear'},
 needs_fault={True, False},
 needs_streaming={'stream-only', 'nonstream-only', 'both/either', 'unclear'},
 needs_second_model={True, False},
 impact={'silent-wrong-action', 'silent-data-loss', 'session-poisoned', 'single-request-error', 'hang-or-loop', 'crash', 'other', 'unclear'})
assert len(d) == 71 and [x['ref'] for x in d] == refs
for x in d:
    if x['in_scope']:
        for k, vs in V.items():
            assert x[k] in vs, (x['ref'], k, x[k])
        assert (x['boundary'] is not None) == (x['location'] == 'interaction'), x['ref']
        assert len(x['trigger'].split()) <= 25, (x['ref'], len(x['trigger'].split()))
        assert len(x['note'].split()) <= 15, (x['ref'], len(x['note'].split()))
        assert set(x) == {'ref', 'in_scope', 'component', 'model_family', 'client', 'trigger', 'note', *V}, x['ref']
    else:
        assert len(x['why_out'].split()) <= 8, x['ref']
n_in = sum(x['in_scope'] for x in d)
print('entries', len(d), 'in_scope', n_in, 'out', len(d) - n_in)
for c, n in collections.Counter(x['component'] for x in d if x['in_scope']).most_common(8):
    print(n, c)
