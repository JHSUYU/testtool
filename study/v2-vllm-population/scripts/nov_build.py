"""Build /bulk/agent-serving/cp/novelty.json from hand-made decisions keyed by (component, root_cause).
Reads candidate/issue files as data only.  usage: nov_build.py CAND_JSON OUT_JSON"""
import json, sys, collections

TD_ARG='tool delimiter inside an argument'; TD_PROSE='tool delimiter in prose'
THINK='think delimiter after reasoning ended'; TRUNC='truncated call returned as a call'
TYPE='argument type fidelity'; WS='argument whitespace fidelity'; ESC='argument escaping'
ZERO='zero-argument call'; MULTI='multiple calls'; TEXT='text next to a call'
NAME='tool name characters'; CHUNK='single call (chunking)'
AMB='AMBIGUOUS: call markup inside reasoning'; KNOB='knob:enable_thinking'
COMP='reasoning/text/call composition'

def T(n): return 'tool:'+n
def R(n): return 'reasoning:'+n
def RT(r,t): return 'reasoning:%s x tool:%s'%(r,t)

D={}   # (component, root_cause) -> (match, refs, why, elsewhere)
def put(comp, rc, match, refs, why, elsewhere=None):
    assert (comp,rc) not in D, (comp,rc)
    D[(comp,rc)]=(match,[('vllm#%d'%r) for r in refs],why,elsewhere or [])

# ---- reusable texts
ENG_THINK=('related',[61206],'Shared parser engine strips literal </think> inside tool args per #61206 (qwen3 reasoning + qwen3_coder); this parser unreported.')
ENG_AMB=('related',[46040],'Engine sibling glm45 reasoning parser reported for tool-call markup before </think> (#46040); this parser unreported.')
ENG_TRUNC=('related',[62051,61206],'Engine-parser sibling: truncated call returned with filled args reported for deepseek_v41/glm47 (#62051) and qwen3_coder.')
ENG_PROSE=('related',[58227,63309],'Stray-opener content loss reported for engine sibling Qwen3 (#58227, cited-only via #63309); this parser unreported.')
def none_chunk(c,rc): put(c,rc,'none',[],'Fails only under multi-token or single-delta chunking; class reported for other parsers (#47907), not this one.',[47907])
def none_trunc(c): put(c,TRUNC,'none',[],'Parser unreported; truncated-call class known for hermes, qwen3_coder, deepseek_v41, glm47 (#47903, #62051).',[62051,47903])
def none_arg(c): put(c,TD_ARG,'none',[],'Parser unreported; delimiter-in-argument class known only for Hermes (#45167) and Olmo3 (#61632).',[61632,45167])
def none_prose(c): put(c,TD_PROSE,'none',[],'Parser unreported; marker-in-prose class known for Hermes (#63309) and InternLM2 (#60341).',[63309])

# ---- reasoning-only / reasoning x tool
put(R('beam_reasoning_parser'),THINK,'none',[],'No beam report in pool; think-marker class known only for qwen3 reasoning, in tool args (#61206).',[61206])
put(RT('deepseek_v41_engine_reasoning_parser','deepseekv41_engine_tool_parser'),THINK,*ENG_THINK)
put(RT('deepseek_v4_engine_reasoning_parser','deepseekv4_engine_tool_parser'),THINK,*ENG_THINK)
put(RT('gemma4_engine_reasoning_parser','gemma4_engine_tool_parser'),COMP,'none',[],'No gemma4 report of text between reasoning and call being dropped in non-streaming.')
put(R('glm47_moe_reasoning_parser'),THINK,'related',[61206],'Engine sibling: think marker after reasoning ended mishandled per #61206 (in tool arg); prose variant unreported.')
put(RT('glm47_moe_reasoning_parser','glm47_moe_tool_parser'),AMB,'related',[46040],'Same parser and trigger (tool-call markup before </think>); #46040 (closed) reported the opposite outcome, call absorbed into reasoning.')
put(RT('glm47_moe_reasoning_parser','glm47_moe_tool_parser'),THINK,*ENG_THINK)
HARM=[46464,45736]
put(R('gptoss_reasoning_parser'),THINK,'related',HARM,'Same Harmony stack: unexpected special token mid-message breaks parsing (#46464) or silently drops content (#45736); trigger differs.')
put(RT('gptoss_reasoning_parser','gptoss_tool_parser'),AMB,'related',HARM,'Same Harmony stack mishandles unexpected channel markers mid-message (#46464, #45736); reasoning-loss symptom itself unreported.')
put(RT('gptoss_reasoning_parser','gptoss_tool_parser'),TEXT,'none',[],'No report of gpt-oss pre-call text being routed to reasoning; text-next-to-call class known for other parsers (#56263).',[56263])
put(RT('gptoss_reasoning_parser','gptoss_tool_parser'),THINK,'related',HARM,'Same Harmony stack mishandles unexpected special tokens mid-message (#46464, #45736); argument truncation symptom unreported.')
put(RT('granite_thinking_engine_reasoning_parser','granite_toolcall_parser'),THINK,*ENG_THINK)
put(RT('minicpmv_reasoning_parser','qwen3_engine_tool_parser'),AMB,*ENG_AMB)
put(RT('minicpmv_reasoning_parser','qwen3_engine_tool_parser'),THINK,'related',[61206],'Same tool parser and trigger as #61206, which pairs qwen3_coder with qwen3 reasoning, not minicpmv.')
put(RT('minimax_m2_reasoning_parser','minimax_m2_tool_parser'),AMB,*ENG_AMB)
put(RT('minimax_m2_reasoning_parser','minimax_m2_tool_parser'),THINK,*ENG_THINK)
put(R('muse_glimmer_reasoning_parser'),THINK,'none',[],'Only muse_glimmer report (#52594) concerns structured outputs; think-marker class known for qwen3 only (#61206).',[61206])
put(RT('muse_glimmer_reasoning_parser','muse_glimmer_tool_parser'),AMB,'none',[],'No muse_glimmer report; call-markup-in-reasoning class known for glm45 (#46040) and kimi_k3 (#53246).',[46040])
put(RT('muse_glimmer_reasoning_parser','muse_glimmer_tool_parser'),MULTI,'none',[],'Fails only when whole output arrives in one delta; single-delta loss known for other parsers (#47907, #43220).',[47907])
put(RT('muse_glimmer_reasoning_parser','muse_glimmer_tool_parser'),THINK,'none',[],'No muse_glimmer report; think-marker-in-argument class known for qwen3 reasoning only (#61206).',[61206])
put(RT('nemotron_v3_engine_reasoning_parser','qwen3_engine_tool_parser'),THINK,'related',[61206],'Same tool parser, trigger and symptom as #61206, which pairs qwen3_coder with qwen3 reasoning, not nemotron_v3.')
put(R('plamo3_engine_reasoning_parser'),THINK,'related',[61206],'Engine sibling: think marker after reasoning ended mishandled per #61206 (in tool arg); prose variant unreported.')
put(RT('plamo3_engine_reasoning_parser','plamo3_engine_tool_parser'),AMB,*ENG_AMB)
put(RT('plamo3_engine_reasoning_parser','plamo3_engine_tool_parser'),THINK,*ENG_THINK)
put(RT('poolside_v1_reasoning_parser','poolside_v1_tool_parser'),THINK,'related',[49379],'Reasoning left in content matches #49379 (poolside_v1 falls back to identity parser); likely not think-tag specific.')
put(RT('qwen3_engine_reasoning_parser','hermes_tool_parser'),AMB,*ENG_AMB)
put(RT('qwen3_engine_reasoning_parser','hermes_tool_parser'),THINK,'same',[61206],'qwen3 reasoning parser strips literal </think> inside a tool argument; issue pairs it with qwen3_coder.')
put(RT('qwen3_engine_reasoning_parser','zaya_engine_tool_parser'),THINK,'same',[61206],'qwen3 reasoning parser strips literal </think> inside a tool argument; issue pairs it with qwen3_coder.')
put(R('response_template_reasoning_parser'),THINK,'none',[],'No hf/response_template parser report in pool; think-marker class known for qwen3 only (#61206).',[61206])
put(R('ripple_engine_reasoning_parser'),THINK,'related',[61206],'Engine sibling: think marker after reasoning ended mishandled per #61206 (in tool arg); prose variant unreported.')
put(RT('ripple_engine_reasoning_parser','ripple_engine_tool_parser'),AMB,*ENG_AMB)
put(RT('ripple_engine_reasoning_parser','ripple_engine_tool_parser'),THINK,*ENG_THINK)
put(RT('seed_oss_engine_reasoning_parser','seed_oss_engine_tool_parser'),AMB,*ENG_AMB)
put(RT('seed_oss_engine_reasoning_parser','seed_oss_engine_tool_parser'),THINK,*ENG_THINK)
put(RT('step3p5_engine_reasoning_parser','step3p5_tool_parser'),THINK,*ENG_THINK)
put(RT('zaya_engine_reasoning_parser','zaya_engine_tool_parser'),THINK,*ENG_THINK)

# ---- apertus / beam
c=T('apertus_tool_parser')
none_chunk(c,TEXT); none_prose(c); none_arg(c); none_trunc(c)
c=T('beam_tool_parser')
none_prose(c); none_arg(c); none_trunc(c)

# ---- deepseek v3.1 (legacy)
c=T('deepseekv31_tool_parser')
for rc in (ESC,TYPE,WS,MULTI,CHUNK,TEXT,NAME,ZERO): none_chunk(c,rc)
put(c,TD_PROSE,'related',[56263],'Sibling deepseek_v3 non-streaming truncates content at the tool-call start token (#56263); v31 unreported.')
none_arg(c)
# ---- deepseek v3.2 / v4 / v4.1 (engine)
c=T('deepseekv32_engine_tool_parser')
put(c,TD_ARG,'related',[53227],'DSML markup/argument confusion reported for sibling deepseek_v4 streaming (#53227, closed); in-argument delimiter trigger unreported.')
put(c,TRUNC,'related',[62051],'Sibling deepseek_v41 truncation returns call with {} or invalid args (#62051); v32 itself unreported.')
c=T('deepseekv3_tool_parser')
for rc in (ESC,TYPE,WS,CHUNK,NAME,ZERO): none_chunk(c,rc)
put(c,MULTI,'related',[60342],'Same parser lost calls in non-streaming regex extraction before (#60342, closed); parallel-call trigger differs.')
put(c,TD_PROSE,'related',[56263],'Same code path: non-streaming truncates content at tool-call start token; #56263 trigger is text after a real call.')
none_arg(c)
c=T('deepseekv41_engine_tool_parser')
put(c,TD_ARG,'related',[62051,53227],'Same parser mishandles malformed DSML blocks (#62051); v4 leaks DSML into args (#53227); in-argument tags unreported.')
put(c,TRUNC,'same',[62051],'deepseek_v41 max_tokens mid-invoke returns a call with {} or invalid args, including truncated phantom names.')
c=T('deepseekv4_engine_tool_parser')
put(c,TD_ARG,'related',[53227],'Same parser: DSML markup corrupts streamed arguments (#53227); trigger there is tag split across deltas.')
put(c,TRUNC,'related',[62051],'Sibling deepseek_v41 truncation returns call with {} or invalid args (#62051); v4 itself unreported.')

# ---- gemma4
c=T('gemma4_engine_tool_parser')
put(c,TYPE,'same',[47906],'Gemma4 engine parser returns bare numeric/boolean/null values as strings; candidate shows it for nested values.')
put(c,TEXT,'none',[],'No gemma4 report of pre-call text dropped in non-streaming; class known for deepseek_v3/hermes trailing text (#56263).',[56263])
put(c,TD_ARG,'related',[44715,53642],'Same parser: string-delimiter and tool-call syntax mishandling inside arguments (#44715, #53642); this trigger unreported.')
put(c,TRUNC,*ENG_TRUNC)

# ---- glm
c=T('glm47_moe_tool_parser')
put(c,TD_PROSE,'related',[60703,55080,63309],'GLM-4.7 stray-marker report #60703 is cited-only (via #63309), unverified; #55080 covers glm45/47 content deletion.')
put(c,TD_ARG,'related',[60703,42167],'Same parser: stray-marker report #60703 (cited-only) and invalid streamed args (#42167); in-argument trigger unreported.')
put(c,TRUNC,'same',[62051],'#62051 reports this truncation live through glm47: partial args streamed, {} with finish tool_calls non-streaming.')

# ---- gpt-oss
c=T('gptoss_tool_parser')
put(c,MULTI,'none',[],'No Harmony report of duplicate identical calls being merged; multiple-call class known for other parsers (#47901).',[47901])
put(c,TD_PROSE,'related',HARM,'Same Harmony stack: unexpected special token mid-message breaks parsing (#46464) or silently drops content (#45736).')
put(c,TD_ARG,'related',HARM,'Same Harmony stack mishandles unexpected special tokens mid-message (#46464, #45736); argument truncation symptom unreported.')
put(c,TRUNC,'related',[45736,62051],'Same Harmony stack lacks end-of-generation validation for non-terminal parser state (#45736, closed); returned partial call unreported.')

# ---- granite
c=T('granite4_tool_parser')
put(c,TD_PROSE,'related',[63309],'Same <tool_call> wire format and streaming hold-back as Hermes #63309; granite4 parser itself unreported.')
put(c,TD_ARG,'related',[45167,61632],'Same <tool_call> JSON wire format as Hermes, whose </tool_call>-in-string bug is #45167 (cited-only); granite4 unreported.')
c=T('granite_toolcall_parser')
none_arg(c)
put(c,TRUNC,*ENG_TRUNC)

# ---- hermes
c=T('hermes_tool_parser')
put(c,TD_PROSE,'same',[63309],'Hermes streaming drops all content after a literal <tool_call> in prose; identical trigger and symptom.')
put(c,TD_ARG,'same',[45167,61632,63309],'Hermes </tool_call> inside a JSON string is #45167, cited-only via #61632/#63309 (not in local pool).')
put(c,TRUNC,'same',[47903],'Hermes max_tokens mid-call: streaming still emits a tool call with partial arguments, finish_reason tool_calls.')

# ---- hunyuan / hy
c=T('hunyuan_a13b_tool_parser')
put(c,KNOB,'none',[],'No report of hunyuan_a13b losing calls or content when enable_thinking is false.')
none_arg(c)
c=T('hy_v3_tool_parser')
none_prose(c); none_arg(c); none_trunc(c)
c=T('hy_v4_tool_parser')
none_chunk(c,MULTI); none_arg(c)

# ---- internlm
c=T('internlm2_tool_parser')
put(c,MULTI,'none',[],'No InternLM2 report of repeated calls causing HTTP 400 or stream errors; class known elsewhere (#47901).',[47901])
put(c,TEXT,'related',[57490,48347],'Same parser loses calls/args depending on chunking: split marker (#57490), whole call in one delta (#48347, cited-only).')
put(c,TD_PROSE,'same',[60341],'InternLM2 streaming drops all content after <|action_start|> when no plugin call follows.')
put(c,TD_ARG,'related',[60348],'Same parser: streamed argument characters dropped (#60348); delimiter-in-argument trigger and HTTP 400 unreported.')
put(c,TRUNC,'related',[60341,62051],'Same parser: generation ending right after <|action_start|> mishandled (#60341); returned partial call unreported.')
put(c,ZERO,'related',[60348],'Same parser: streamed arguments corrupted (#60348); zero-argument trigger unreported.')

# ---- jamba
c=T('jamba_tool_parser')
for rc in (ESC,TYPE,WS,CHUNK,TEXT,NAME): none_chunk(c,rc)
put(c,MULTI,'none',[],'No jamba report; single-delta loss and empty-argument streaming bugs known for other parsers (#47907, #47901).',[47907,47901])
none_prose(c); none_arg(c); none_trunc(c)
put(c,ZERO,'none',[],'No jamba report; empty-argument streaming bugs known for xlam/hunyuan (#47901) and gemma4 (#45449).',[47901])

# ---- kimi
c=T('kimi_k2_tool_parser')
put(c,TD_PROSE,'related',[58227,55080,63309],'Engine siblings lose prose after stray opener (#58227, cited-only); #55080 names kimi_k2 deleting tool-call-shaped content.')
put(c,TD_ARG,'related',[41739,44906],'Same parser forwards invalid-JSON or markup-laden arguments (#41739, #44906); in-argument delimiter trigger unreported.')
put(c,TRUNC,'related',[62051,41739],'Engine sibling truncation report (#62051); kimi_k2 forwarding invalid JSON arguments is #41739.')
put(T('kimi_k3_tool_parser'),TD_ARG,'none',[],'Parser unreported; delimiter-in-argument class known only for Hermes (#45167) and Olmo3 (#61632).',[61632,45167])

# ---- pythonic family
c=T('lfm2_tool_parser')
none_prose(c)
put(c,TD_ARG,'related',[61632,67985],'Pythonic-family sibling Olmo3 drops calls when an argument contains its close tag (#61632); lfm2 unreported.')
put(c,NAME,'none',[],'No pythonic-family report; hyphenated tool names rejected only reported for FunctionGemma (#57950).',[57950])
c=T('llama4_pythonic_tool_parser')
put(c,ESC,'none',[],'No report of llama4_pythonic dropping calls whose string arguments contain quotes, newlines or code.')
put(c,TYPE,'none',[],'No llama4_pythonic report; typed values returned as strings known for gemma4 (#47906) and step3 (#65273).',[47906])
put(c,WS,'none',[],'No report of llama4_pythonic dropping calls whose string arguments contain raw newlines.')
put(c,MULTI,'none',[],'Symptom is int-to-string in a parallel call; no llama4_pythonic report, class known for gemma4 (#47906).',[47906])
put(c,TEXT,'none',[],'Only llama4_pythonic report (#46863) is a JSON-vs-pythonic format mismatch, not text before a call.',[56263])
put(c,TD_ARG,'none',[],'Failure tracks raw newline in the argument, not the delimiter; unreported for llama4_pythonic.',[61632])
put(c,NAME,'none',[],'No pythonic-family report; hyphenated tool names rejected only reported for FunctionGemma (#57950).',[57950])
c=T('olmo3_tool_parser')
put(c,TEXT,'none',[],'Olmo3 reports cover close tag in argument (#61632) and reasoning deltas, not text before a call.',[56263])
put(c,TD_ARG,'same',[61632],'Olmo3 non-streaming drops the call when a string argument contains </function_calls>; exact match.')
put(c,NAME,'none',[],'No pythonic-family report; hyphenated tool names rejected only reported for FunctionGemma (#57950).',[57950])

# ---- llama json
c=T('llama_json_engine_tool_parser')
put(c,MULTI,'none',[],'No llama3_json/llama4_json report of repeated calls being dropped; class known elsewhere (#47901).',[47901])
put(c,TEXT,'none',[],'No llama3_json/llama4_json report of calls unparsed after leading text; class known elsewhere (#56263).',[56263])
put(c,TRUNC,'related',[42210,62051],'Same parser: generation cut inside partial tool-call JSON mishandled in streaming (#42210, stop string); symptom differs.')

# ---- longcat (subclass of hermes)
c=T('longcat_tool_parser')
put(c,TD_PROSE,'related',[63309],'Longcat subclasses the Hermes parser; Hermes streaming prose-marker content loss is #63309.')
put(c,TD_ARG,'related',[45167,63358],'Longcat subclasses the Hermes parser; Hermes </tool_call>-in-string bug is #45167 (cited-only).')
put(c,TRUNC,'related',[47903],'Longcat subclasses the Hermes parser; Hermes streaming truncated-call behaviour is #47903.')

# ---- minicpm5
c=T('minicpm5xml_tool_parser')
put(c,WS,'none',[],'No minicpm5 report of streamed arguments left unterminated or whitespace altered.')
put(c,KNOB,'none',[],'No report of minicpm5 tool calls left unparsed in content depending on enable_thinking.')
none_chunk(c,MULTI)
put(c,TEXT,'none',[],'No minicpm5 report of pre-call text dropped; text-next-to-call class known elsewhere (#56263).',[56263])
put(c,THINK,'none',[],'No minicpm5 report; think-marker-in-argument class known for qwen3 reasoning only (#61206).',[61206])
none_arg(c); none_trunc(c)

# ---- minimax
c=T('minimax_m2_tool_parser')
put(c,TD_PROSE,*ENG_PROSE); none_arg(c); put(c,TRUNC,*ENG_TRUNC)
c=T('minimax_m3_tool_parser')
put(c,TYPE,'related',[46924,43238],'Engine XML-parameter siblings qwen3_coder/qwen3_xml stringify nested objects and arrays (#46924, #43238); minimax_m3 unreported.')
none_arg(c); put(c,TRUNC,*ENG_TRUNC)

# ---- mistral
c=T('mistral_tool_parser')
put(c,TD_PROSE,'related',[58227,55080,63309],'Engine siblings lose prose after stray opener (#58227, cited-only); #55080 names mistral deleting tool-call-shaped content.')
none_arg(c); put(c,TRUNC,*ENG_TRUNC)

# ---- muse
c=T('muse_glimmer_tool_parser')
put(c,TYPE,'related',[64517,65273],'Muse-family schema coercion bugs #64517/#64546 are cited-only (via #65273); candidate over-coerces strings, opposite direction.')
none_chunk(c,MULTI); none_arg(c)
none_arg(T('muse_tool_parser'))

# ---- plamo3 / poolside
c=T('plamo3_engine_tool_parser')
put(c,TD_PROSE,*ENG_PROSE); none_arg(c); put(c,TRUNC,*ENG_TRUNC)
c=T('poolside_v1_tool_parser')
none_prose(c); none_arg(c); none_trunc(c)

# ---- qwen3 engine (qwen3_coder / qwen3_xml)
c=T('qwen3_engine_tool_parser')
put(c,TD_PROSE,'related',[58227,47137,63309],'Qwen3 engine prose-opener loss #58227 (cited-only) reportedly fixed in October; candidate persists on v0.34.0, so not identical.')
put(c,TD_ARG,'related',[61206,67923],'Same parser corrupts literal markers inside parameter values: think tags (#61206), parameter tags (#67923); tool tags unreported.')
put(c,TRUNC,'same',[61206,47137],'qwen3_coder call cut by the token limit is still returned as a tool call with partial/empty arguments.')

# ---- response_template (hf)
c=T('response_template_tool_parser')
none_prose(c); none_arg(c)

# ---- ripple / seed_oss / step / zaya
c=T('ripple_engine_tool_parser')
put(c,TD_PROSE,*ENG_PROSE); none_arg(c); put(c,TRUNC,*ENG_TRUNC)
c=T('seed_oss_engine_tool_parser')
put(c,ESC,'none',[],'No report of seed_oss stripping trailing newlines from code-payload string arguments.')
put(c,TYPE,'related',[46924,43238],'Engine XML-parameter siblings qwen3_coder/qwen3_xml stringify nested objects and arrays (#46924, #43238); seed_oss unreported.')
put(c,WS,'none',[],'No report of leading/trailing whitespace stripped from string arguments for seed_oss or any sibling.')
put(c,TD_PROSE,'related',[58227,55080,63309],'Engine siblings lose prose after stray opener (#58227, cited-only); #55080 names seed_oss deleting tool-call-shaped content.')
none_arg(c); put(c,TRUNC,*ENG_TRUNC)
c=T('step3p5_tool_parser')
none_arg(c); put(c,TRUNC,*ENG_TRUNC)
c=T('step5_tool_parser')
put(c,TD_ARG,'related',[61206,67923],'step5 subclasses the Qwen3 engine parser, which corrupts literal markers inside parameter values (#61206, #67923).')
put(c,TRUNC,'related',[61206,47137],'step5 subclasses the Qwen3 engine parser; its truncated-call behaviour is reported for qwen3_coder (#61206).')
c=T('zaya_engine_tool_parser')
none_arg(c); put(c,TRUNC,*ENG_TRUNC)

# ---- xlam
c=T('xlam_tool_parser')
XL='Same parser: streaming argument extraction already reported broken (#60343, #47901); duplicated-arguments-under-chunking symptom unreported.'
put(c,ESC,'related',[60343],XL)
put(c,TYPE,'related',[60343],'Same parser: streamed args empty for nested values or braces in strings (#60343); chunk-duplicated arguments unreported.')
put(c,WS,'related',[60343],XL)
put(c,MULTI,'same',[47901],'xLAM streaming loses the arguments of calls that follow an empty-argument call in a parallel response.')
put(c,CHUNK,'related',[60343,47901],'Chunk-dependent duplicated arguments unreported; xlam streaming bugs #60343/#47901 cover the brace-in-string and empty-argument families only.')
put(c,TD_ARG,'same',[60343],'xLAM streaming regex empties/truncates arguments when a string value contains braces, as the call-like payload does.')
put(c,NAME,'related',[60343],XL)
put(c,ZERO,'related',[47901],'Same parser: empty-argument calls break streamed arguments (#47901, needs parallel calls); duplicated {} unreported.')

# merged legacy 'single call (chunking)' candidates (may bundle many input families)
for _p in ('deepseekv31_tool_parser','deepseekv3_tool_parser','jamba_tool_parser'):
    D[(T(_p),CHUNK)]=('none',[],'No report for this parser; streaming chunk-dependence known for other parsers (#47907 granite, #57490 internlm, #45256 qwen3_coder).',[47907])

def main():
    cand=json.load(open(sys.argv[1]))
    out=[]; missing=[]; seen=set()
    for x in cand:
        k=(x['component'],x['root_cause'])
        if k in seen: raise SystemExit('duplicate candidate key %r'%(k,))
        seen.add(k)
        if k not in D: missing.append(k); continue
        m,refs,why,_=D[k]
        assert m in('same','related','none'); assert len(refs)<=3
        assert len(why.split())<=20,(k,len(why.split()),why)
        assert (m=='none')==(not refs),k
        out.append({'component':x['component'],'root_cause':x['root_cause'],'match':m,'refs':refs,'why':why})
    if missing:
        for k in missing: print('NO DECISION',k)
        raise SystemExit(1)
    unused=[k for k in D if k not in seen]
    json.dump(out,open(sys.argv[2],'w'),indent=1,ensure_ascii=False)
    print('wrote',len(out),'unused decisions:',len(unused))
    cnt=collections.Counter(o['match'] for o in out); print('match counts',dict(cnt))
    nn=collections.Counter(o['root_cause'] for o in out if o['match']=='none'); print('none per class',dict(nn))
    tot=collections.Counter(o['root_cause'] for o in out); print('total per class',dict(tot))
    rc=collections.Counter(r for o in out for r in o['refs']); print('top refs',rc.most_common(8))
    pure=[(o['component'],o['root_cause']) for o in out if o['match']=='none' and not D[(o['component'],o['root_cause'])][3]]
    print('none with class unreported on ANY parser:',len(pure)); [print('   ',p) for p in pure]
    cited={'vllm#45167','vllm#58227','vllm#60703','vllm#48347','vllm#64517'}
    print('same resting only on cited-only refs:',[(o['component'],o['root_cause']) for o in out if o['match']=='same' and o['refs'][0] in cited])
    print('entries citing a cited-only ref:',sum(1 for o in out if set(o['refs'])&cited))

if __name__=='__main__': main()
