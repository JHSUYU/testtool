#!/usr/bin/env python3
"""Manual coding of the 185 full issue records -> coding.json + coding-summary.md.

Codes were assigned by reading every record; this script only stores them,
joins them to the headings parsed from the source files, validates, and tabulates.
"""
import json, re, sys
from collections import Counter, OrderedDict

D = "/users/ZhenyuLi/agent-serving-study/issues/"
FILES = ["vllm-frontend.md", "other-frontends.md", "gateway-sdk.md", "agent-frameworks.md"]

T, F, U = True, False, "unclear"
LOC = {"S": "single-layer", "I": "interaction", "U": "unclear"}
BND = {"FG": "framework<->gateway/sdk", "REQ": "client/gateway<->frontend-request",
       "RESP": "frontend-response<->client", "TP": "template<->parser",
       "MP": "model-output<->parser", "AA": "agent<->agent", "OT": "other", None: None}
MB = {"none": "none", "par": "parallel-calls", "reas": "reasoning/thinking",
      "tpc": "text-plus-call", "spec": "special-chars/in-band-markup-in-args",
      "empty": "empty/zero-arg/null-args", "malf": "malformed-or-unexpected-format",
      "long": "long-output/truncation", "other": "other", "unclear": "unclear"}
ST = {"SO": "stream-only", "NS": "nonstream-only", "BE": "both/either", "U": "unclear"}
IMP = {"SWA": "silent-wrong-action", "SDL": "silent-data-loss", "SP": "session-poisoned",
       "SRE": "single-request-error", "HL": "hang-or-loop", "CR": "crash", "OT": "other", "U": "unclear"}

# (id, is_pr, loc, boundary, multi_turn, model_behaviour, fault, streaming, second_model, impact, note)
C = {}

C["vllm-frontend.md"] = [
 ("A1", F,"I","REQ", T,"none", F,"BE",F,"SDL","silent prompt corruption (literal None); later repetition loops"),
 ("A2", F,"I","REQ", T,"none", F,"BE",F,"SDL","intra-frontend: content-format detection vs template; client history ordinary"),
 ("A3", F,"I","REQ", T,"empty",F,"BE",F,"SP", ""),
 ("A4", F,"S",None,  T,"none", F,"BE",F,"SRE","shipped template rejects canonical tool history; likely persists on replay"),
 ("A5", F,"I","TP",  T,"none", F,"SO",F,"SRE","streamed id generation vs template id check; likely persists on replay"),
 ("A6", T,"I","TP",  T,"none", F,"U", F,"SDL","id handling filed under template<->parser (parse/render round trip)"),
 ("A7", T,"I","MP",  T,"malf", F,"U", F,"SDL","also parser vs history post-processing guard"),
 ("A8", F,"U",None,  T,"tpc",  F,"U", F,"OT", "diagnosis disputed; quality drift persisting across later turns"),
 ("A9", F,"I","REQ", T,"reas", F,"BE",F,"SDL",""),
 ("A10",F,"I","REQ", T,"reas", F,"BE",F,"SDL","intra-frontend: API field rename vs vendor templates"),
 ("A11",F,"I","TP",  T,"reas", F,"SO",F,"SDL",""),
 ("A12",F,"U",None,  T,"reas", F,"SO",F,"SDL","root cause unconfirmed; only one template/model variant affected"),
 ("A13",F,"S",None,  F,"other",F,"SO",F,"SDL","needs turn-initial tool call without thinking block; multi-turn only makes it likely"),
 ("A14",F,"I","TP",  T,"none", F,"BE",F,"SDL","failure needs model to imitate malformed rendered call"),
 ("A15",T,"I","REQ", T,"none", F,"BE",F,"SDL","client-produced orphan; frontend lacks validation, renders silently"),
 ("A16",F,"I","REQ", F,"none", F,"BE",F,"SDL","silent prompt alteration; behavioural effect only with 24-tool payload"),
 ("B1", F,"S",None,  T,"none", F,"BE",F,"SDL","server-held Responses store, not client-replayed history"),
 ("B2", F,"I","REQ", T,"none", F,"BE",F,"SRE","every 2nd request fails; likely persists, persistence not stated"),
 ("B3", F,"I","REQ", T,"none", F,"BE",F,"SRE","three distinct failures; coded by first (history validation); likely persists"),
 ("B4", F,"U",None,  U,"spec", F,"U", F,"SP", "root-cause location disputed; failed after five good turns"),
 ("B5", F,"S",None,  T,"reas", F,"BE",F,"SDL","accepted-but-ignored request field; reasoning markup leaks into answer"),
 ("B6", F,"S",None,  F,"par",  F,"SO",F,"SRE","intra-frontend event generator vs parser delta shape; stream aborts"),
 ("C1", F,"I","REQ", T,"none", F,"BE",F,"SRE","intra-frontend adapter vs Mistral tokenizer; likely persists on replay"),
 ("C2", F,"I","REQ", F,"none", F,"BE",F,"SRE","every request from that client version fails"),
 ("C3", F,"I","REQ", F,"none", F,"BE",F,"SDL","silent prompt mis-render; quality loss"),
 ("C4", F,"I","REQ", F,"none", F,"BE",F,"SRE",""),
 ("C5", F,"I","RESP",T,"reas", F,"BE",F,"SDL",""),
 ("C6", F,"I","REQ", T,"none", F,"BE",F,"SP", ""),
 ("C7", F,"S",None,  F,"none", F,"SO",F,"HL", "invalid SSE event per dialect; strict client rejects and retries"),
 ("C8", F,"I","REQ", T,"none", F,"BE",F,"SDL","silent prompt mis-render; model stops calling tools"),
 ("D1", F,"S",None,  F,"none", F,"SO",F,"SDL","parser vs engine delta coalescing; malformed tool call"),
 ("D2", F,"S",None,  F,"none", F,"SO",F,"SDL","needs concurrent load (multi-token engine outputs)"),
 ("D3", F,"S",None,  F,"none", F,"SO",F,"SDL","needs concurrent load; never single-stream"),
 ("D4", F,"S",None,  F,"reas", F,"SO",F,"SDL","intra-frontend reasoning/tool parser composition"),
 ("D5", T,"S",None,  F,"none", F,"SO",F,"SDL","intra-frontend serializer vs parser delta shape"),
 ("D6", F,"U",None,  F,"none", F,"SO",F,"SRE","low confidence; gateway possibly in path; client-side validation error"),
 ("D7", F,"S",None,  F,"long", T,"SO",F,"SDL","truncated call reported complete; non-stream path leaks raw markup instead"),
 ("D8", F,"I","MP",  F,"other",F,"SO",F,"SDL","plain content starting with '{' taken as tool call"),
 ("E1", F,"I","MP",  F,"malf", F,"U", F,"SDL","tool call inside think block; non-streaming confirmed only"),
 ("E2", F,"S",None,  F,"reas", F,"U", F,"SRE","intra-frontend reasoning parser vs tool_choice=required path"),
 ("E3", F,"S",None,  F,"reas", F,"U", F,"SRE","AssertionError on request; whole output classified as reasoning"),
 ("E4", F,"I","TP",  F,"reas", F,"U", F,"SDL","config-dependent (no reasoning parser); static analysis only"),
 ("E5", F,"I","MP",  F,"spec", F,"U", F,"SWA","in-band markup quoted in reasoning/content, not args"),
 ("E6", F,"I","MP",  F,"spec", F,"NS",F,"SWA","marker text in output or user prompt; streaming also wrong for qwen3"),
 ("E7", F,"I","TP",  F,"none", F,"U", F,"SDL","grammar silently not enforced; depends on template variant"),
]

C["other-frontends.md"] = [
 ("A1", F,"I","TP",  T,"spec", F,"BE",F,"SWA","non-ASCII args; model imitates escaped form and emits wrong characters"),
 ("A2", F,"S",None,  T,"none", F,"BE",F,"SP", "classified client bug (suspected compaction orphan); server returns template 500"),
 ("A3", F,"U",None,  U,"unclear",F,"U",F,"CR","two unconfirmed causes: content:null echo vs parser throwing on model output"),
 ("A4", F,"I","REQ", T,"none", F,"BE",F,"SRE","why client resends an incomplete assistant turn is not stated; intermittent"),
 ("A5", F,"I","TP",  T,"other",F,"U", F,"SDL","non-canonical whitespace at boundaries; main effect is cache invalidation"),
 ("A6", F,"I","REQ", T,"none", F,"BE",F,"SP", "multi-turn per record; actual condition is a non-leading system message"),
 ("A7", F,"I","MP",  F,"malf", F,"NS",F,"SRE",""),
 ("A8", F,"I","OT",  F,"none", F,"BE",F,"SWA","grammar key order vs model's schema order; needs agent-sized request"),
 ("A9", F,"I","MP",  F,"spec", F,"U", F,"CR", "unpaired surrogate; may be parser-internal partial-JSON handling"),
 ("A10",F,"I","OT",  F,"malf", F,"SO",F,"SRE","grammar vs parser; non-stream untested; related case leaks raw tokens"),
 ("A11",F,"I","MP",  U,"malf", F,"U", F,"SRE","tool call inside think; also grammar trigger vs parser state"),
 ("A12",F,"I","REQ", T,"malf", F,"SO",F,"SDL","client omits reasoning in history; model then calls tool inside think"),
 ("A13",F,"S",None,  F,"spec", F,"U", F,"SWA","leading/trailing whitespace in argument values"),
 ("A14",F,"I","REQ", T,"none", F,"BE",F,"SDL",""),
 ("A15",F,"S",None,  F,"none", F,"U", F,"SDL","args double-quoted; client-side schema validation error follows"),
 ("B1", F,"I","MP",  F,"malf", F,"U", F,"SDL",""),
 ("B2", F,"I","REQ", T,"malf", F,"U", F,"SRE","client omits thinking in history; model output degrades; residual case unexplained"),
 ("B3", F,"I","REQ", T,"spec", F,"BE",F,"HL", "reporter's analysis; maintainer attributes to cloud service; literal tag in content"),
 ("B4", F,"I","REQ", F,"none", F,"BE",F,"SDL","in-band tag in user/tool content, not model output"),
 ("B5", F,"I","REQ", T,"none", F,"BE",F,"SP", "client-malformed history tolerated locally, rejected on cloud path"),
 ("B6", F,"I","REQ", T,"none", F,"BE",F,"SDL","root cause unconfirmed; /v1 conversion vs template"),
 ("B7", F,"S",None,  F,"none", T,"BE",F,"SDL","by design; single oversized message also triggers"),
 ("B8", F,"S",None,  F,"none", T,"BE",F,"SDL",""),
 ("B9", F,"I","MP",  F,"long", T,"U", F,"SRE","truncation handling filed as parser assumption about model text"),
 ("B10",F,"I","REQ", T,"reas", F,"U", F,"SDL","blame split: model vs empty think blocks rendered for history"),
 ("B11",F,"I","REQ", T,"none", F,"BE",F,"SDL","silent reorder of system message; prefix cache invalidated"),
 ("B12",F,"I","REQ", T,"tpc",  F,"U", F,"SDL","direction of loss unverified; malformed tool name returned"),
 ("C1", F,"S",None,  F,"spec", F,"SO",F,"HL", "seven defects; also parallel calls, max_tokens, cross-request state leak"),
 ("C2", F,"I","REQ", T,"reas", F,"U", F,"SDL","also encoder-appended <think> vs reasoning parser; maintainers call it expected"),
 ("C3", F,"U",None,  F,"unclear",F,"U",F,"SWA","suspected grammar-constrained decoding vs model; not settled"),
 ("C4", F,"I","MP",  F,"spec", F,"BE",F,"SDL","literal closing tag quoted in reasoning; streaming worse"),
 ("C5", F,"S",None,  F,"par",  F,"SO",F,"SDL","needs load or large stream-interval; first call dropped"),
 ("C6", F,"I","RESP",F,"none", F,"SO",F,"SDL",""),
 ("D1", F,"I","REQ", T,"none", F,"BE",F,"SDL","tool_call id format vs model training distribution"),
 ("D2", F,"I","OT",  U,"unclear",F,"U",F,"OT","aggregate vendor benchmark, multiple causes; schema-accuracy gap"),
 ("D3", F,"U",None,  T,"malf", F,"U", F,"SDL","root cause not stated; collector infers template/parser double-encoding"),
 ("D4", F,"I","OT",  T,"none", F,"BE",F,"SDL","spec vs reference renderer vs HF template; format drift"),
 ("D5", F,"I","TP",  T,"none", F,"U", F,"SRE","silent history mismatch precedes strict-parser exception"),
 ("D6", T,"I","REQ", T,"reas", F,"BE",F,"SDL","HF discussion PR; template design choice; prefix cache loss"),
 ("D7", T,"I","REQ", T,"none", F,"BE",F,"SRE","HF discussion PR; latent (predicted); likely persists on replay"),
 ("D8", F,"I","REQ", T,"none", F,"U", F,"SRE","gateway-minted id rejected on replay; likely persists"),
 ("E1", F,"S",None,  T,"none", F,"BE",F,"HL", "root cause unconfirmed (router input type drops tool_calls)"),
 ("E2", F,"I","MP",  F,"spec", F,"U", F,"SDL","markup mentioned in reasoning; symptom described only as failed parse"),
 ("E3", F,"S",None,  U,"none", T,"U", F,"SDL","undiagnosed; streaming closes silently, non-streaming returns error per commenter"),
 ("E4", F,"I","MP",  F,"malf", F,"U", F,"SDL",""),
]

C["gateway-sdk.md"] = [
 ("1",  F,"S",None,  F,"none", F,"SO",F,"SWA","invalid stream grammar; strict client runs each tool twice"),
 ("2",  F,"I","RESP",F,"par",  F,"SO",F,"SDL","client-side validation error follows"),
 ("3",  F,"S",None,  F,"par",  F,"SO",F,"SDL","corruption on turn N; 500 surfaces one turn later"),
 ("4",  F,"I","REQ", T,"none", F,"BE",F,"SDL",""),
 ("5",  F,"I","REQ", T,"reas", F,"BE",F,"SDL","two paths: wrong mapping (silent) and backend 4xx"),
 ("6",  F,"I","REQ", T,"reas", F,"BE",F,"SDL",""),
 ("7",  F,"I","REQ", T,"reas", F,"SO",F,"SP", ""),
 ("8",  F,"I","REQ", T,"reas", F,"BE",F,"SP", ""),
 ("9",  F,"S",None,  T,"reas", F,"BE",F,"SRE","internal field leak; only strict upstreams reject; likely persists"),
 ("10", F,"S",None,  T,"reas", F,"BE",F,"SDL","duplication and cost, not loss"),
 ("11", F,"I","RESP",F,"other",F,"BE",F,"HL", "model runs server-side tool; gateway presents it as pending call"),
 ("12", F,"I","RESP",F,"none", F,"SO",F,"SDL",""),
 ("13", F,"I","RESP",F,"par",  F,"SO",F,"SDL","empty arguments delivered; whether a tool then executes depends on client"),
 ("14", F,"S",None,  T,"other",F,"BE",F,"SDL","same function called repeatedly; results mis-bound; 4xx on strict providers"),
 ("15", F,"S",None,  T,"none", F,"NS",F,"SRE","self-made field; strict backend rejects; likely persists on replay"),
 ("16", F,"S",None,  T,"none", F,"SO",F,"SRE","self-emitted empty text block; strict Bedrock rejects; likely persists"),
 ("17", F,"I","FG",  T,"reas", F,"SO",F,"SDL",""),
 ("18", F,"S",None,  T,"reas", F,"BE",F,"SDL","three loss points across composed translation path"),
 ("19", F,"I","REQ", T,"reas", F,"BE",T,"SRE","issuer = different deployment of same model; usually masked by retries"),
 ("20", F,"S",None,  F,"reas", T,"SO",F,"SRE","fallback is the lost remedy, not a trigger; no second model needed"),
 ("21", F,"S",None,  F,"reas", F,"SO",F,"SDL","invalid stream grammar; SDK silently drops misplaced thinking_delta"),
 ("22", F,"S",None,  F,"other",T,"SO",F,"SDL","zero-output, thinking-only or upstream error finish laundered as end_turn"),
 ("23", F,"I","RESP",F,"none", F,"SO",F,"SDL","one call becomes two erroneous calls; 400 next request per commenter"),
 ("24", F,"I","RESP",F,"none", F,"SO",F,"SDL","empty-name call dispatched; no maintainer confirmation"),
 ("25", F,"I","REQ", T,"reas", F,"BE",F,"SRE","likely persists on replay; provider later relaxed requirement"),
 ("26", F,"I","RESP",F,"reas", F,"U", F,"SDL","tracking issue; thought-signature 4xx variant needs turn 2"),
 ("27", F,"I","AA",  F,"none", T,"BE",T,"SRE","request built for provider A sent to fallback B; SDK exception"),
 ("28", F,"S",None,  T,"reas", F,"U", F,"SRE","capture/echo namespace mismatch inside SDK; likely persists on replay"),
 ("29", F,"I","RESP",F,"reas", F,"SO",F,"SDL","structural fragmentation; no content lost"),
 ("30", F,"S",None,  T,"malf", F,"U", F,"SP", "latent on lenient api.openai.com; strict backends reject"),
 ("31", F,"I","REQ", T,"none", F,"BE",F,"SRE","likely persists on replay; persistence not stated"),
 ("32", F,"S",None,  F,"tpc",  F,"SO",F,"SDL","multi-step stream, not history replay; text parts merged"),
 ("33", F,"I","AA",  T,"reas", F,"BE",T,"SDL","foreign or unsigned thinking; persisted history alone may suffice"),
 ("34", F,"I","RESP",F,"par",  F,"U", F,"SWA","provider returns duplicate or empty call ids"),
 ("35", F,"I","FG",  T,"none", F,"BE",F,"SDL","UI client vs server-held history; duplication and cost"),
 ("36", F,"I","REQ", T,"malf", F,"BE",F,"SRE","thinking on; text instead of output tool; validation retry, not env fault"),
 ("37", F,"I","RESP",T,"tpc",  F,"SO",F,"SP", ""),
 ("38", F,"I","RESP",F,"par",  F,"SO",F,"SDL",""),
 ("39", F,"S",None,  T,"none", F,"BE",F,"SRE","likely persists (every post-tool request); silent context loss on lenient endpoints"),
 ("40", F,"S",None,  T,"none", F,"BE",F,"SRE","SDK exception on second turn; likely persists"),
 ("41", F,"I","AA",  T,"none", F,"U", T,"SRE",""),
 ("42", F,"I","FG",  T,"reas", F,"U", F,"SDL",""),
 ("43", F,"S",None,  F,"reas", F,"SO",F,"SDL","reporter analysis possibly incomplete; client validation errors follow"),
 ("44", F,"I","AA",  F,"none", T,"BE",T,"SRE","body for one protocol sent to next model; masked by third hop"),
 ("45", F,"I","REQ", T,"reas", F,"U", F,"SRE","signature lost on response hop; likely persists on replay"),
]

C["agent-frameworks.md"] = [
 ("1",  F,"S",None,  T,"none", F,"BE",F,"SRE","framework-only defect (orphan after trim); disputed bug vs devx; not shown live"),
 ("2",  F,"S",None,  T,"none", F,"BE",F,"SRE","framework-only defect (orphan after summarization); offline probe"),
 ("3",  F,"S",None,  T,"none", F,"BE",F,"SRE","framework-only defect (orphan after truncation); offline probe"),
 ("4",  F,"S",None,  T,"none", F,"BE",F,"SP", "framework-only defect (orphan after truncation)"),
 ("5",  F,"I","REQ", T,"none", F,"BE",F,"SP", "template-specific user-turn requirement; blame disputed across layers"),
 ("6",  F,"S",None,  T,"reas", F,"BE",F,"SRE","window cut breaks Responses reasoning adjacency; intermittent; offline probe"),
 ("7",  F,"I","REQ", T,"reas", F,"BE",F,"SRE","provider-specific thinking-turn rule; maintainer could not reproduce"),
 ("8",  F,"S",None,  T,"reas", F,"BE",F,"SDL","4xx instead when strict flag set"),
 ("9",  F,"I","RESP",T,"tpc",  F,"SO",F,"SP", "same issue as gateway-sdk record 37"),
 ("10", F,"S",None,  T,"par",  F,"BE",F,"SP", "timing race, not a fault; rejected by strict third-party provider"),
 ("11", F,"I","REQ", T,"par",  F,"BE",F,"SP", "tolerated by first-party backend, rejected by strict relays"),
 ("12", F,"S",None,  T,"none", F,"BE",F,"SP", "item lacks call_id; only strict upstreams reject"),
 ("13", F,"I","REQ", F,"none", F,"BE",F,"SRE","first prompt of every session fails"),
 ("14", F,"I","REQ", T,"none", F,"BE",F,"SRE","provider contract changed with model generation; likely persists"),
 ("15", F,"I","REQ", T,"none", F,"BE",F,"SRE","closed as expected behaviour"),
 ("16", F,"I","REQ", F,"none", F,"BE",F,"SRE","silent empty completion on older model; step limit by config"),
 ("17", F,"I","REQ", T,"long", T,"BE",F,"SRE","reasoning-only output hits length; recovery replays empty assistant turn"),
 ("18", F,"S",None,  T,"none", T,"BE",F,"SDL","tool raises or call fails validation; offline probe"),
 ("19", F,"I","AA",  T,"none", F,"BE",F,"SRE","single framework: delegation bookkeeping duplicates history; likely persists"),
 ("20", F,"S",None,  T,"none", T,"BE",F,"SRE","framework raises INVALID_CHAT_HISTORY on resume; likely persists"),
 ("21", F,"S",None,  T,"none", T,"BE",F,"SP", ""),
 ("22", F,"S",None,  T,"none", T,"BE",F,"SP", "max_turns exit counted as fault; offline probe, live 400 unverified"),
 ("23", F,"S",None,  T,"par",  T,"BE",F,"SDL","duplicate external side effects likely; offline probe"),
 ("24", F,"I","AA",  T,"none", T,"BE",F,"SP", "record labels it loop: delegation re-dispatched on every message"),
 ("25", F,"S",None,  T,"none", T,"BE",F,"SP", ""),
 ("26", F,"I","AA",  T,"par",  F,"BE",F,"SRE","error text not seen; reporter's diagnosis"),
 ("27", F,"I","AA",  T,"reas", F,"BE",F,"SRE","same model both sides"),
 ("28", F,"I","AA",  T,"reas", F,"BE",T,"SRE",""),
 ("29", F,"I","REQ", T,"none", F,"BE",T,"SRE","arises via cross-model handoff; blame split SDK/vLLM/usage"),
 ("30", F,"I","AA",  F,"none", F,"BE",T,"SRE","child's first request; vendor-private item type"),
 ("31", F,"I","AA",  F,"none", F,"BE",T,"SDL","child's first request, so not history replay"),
 ("32", F,"I","AA",  T,"none", F,"BE",T,"SRE","likely persists on replay; persistence not stated"),
 ("33", F,"I","AA",  T,"none", F,"BE",T,"SP", "stated non-retryable"),
 ("34", F,"I","AA",  T,"unclear",F,"U",T,"SRE","which provider-specific data breaks is not specified"),
 ("35", F,"I","REQ", T,"reas", F,"BE",F,"SP", "session began on another provider id; its role unclear"),
 ("36", F,"I","AA",  T,"none", F,"BE",T,"OT", "silent model switch; cost/quality; not confirmed by maintainers"),
 ("37", F,"I","AA",  F,"none", F,"BE",F,"SRE","child config derived from parent state; fails at every such spawn"),
 ("38", F,"I","RESP",T,"none", T,"U", F,"HL", "overflow classified by transport position (HTTP 400 vs in-stream event)"),
 ("39", F,"I","RESP",T,"none", T,"BE",F,"SP", "advertised vs enforced limit; unknown error wording"),
 ("40", F,"I","REQ", T,"none", T,"BE",F,"SRE","token estimate vs server tokenizer; run crashes during recovery; offline probe"),
 ("41", F,"S",None,  T,"none", T,"BE",F,"SRE","three futile retries only delay the error"),
 ("42", F,"I","AA",  T,"other",F,"U", F,"SDL","summary model returns empty text; same model may suffice; offline probe"),
 ("43", F,"S",None,  F,"long", T,"U", F,"SDL","adapters disagree; maintainer declined; later reproduced on Ollama"),
 ("44", F,"S",None,  F,"long", T,"SO",F,"SWA",""),
 ("45", F,"S",None,  F,"none", T,"SO",F,"SDL","history gets a message the model never produced"),
 ("46", F,"I","REQ", T,"none", F,"U", F,"SP", "capability inferred from provider display name; reporter's source reading"),
 ("47", F,"S",None,  T,"none", F,"BE",F,"SDL","tool schema omitted after tool result; loop silently stops"),
 ("48", F,"I","REQ", T,"none", T,"BE",F,"SP", "token budget vs byte limit; fault = request-size rejection"),
 ("49", F,"I","RESP",T,"none", T,"BE",F,"SP", "filed as error-dialect mismatch; root is byte vs token budget"),
 ("50", F,"I","FG",  F,"none", F,"BE",F,"SRE","proxy omits max_output_tokens; also budget semantics vs backend"),
]

# Borderline location calls (not part of the JSON; used only for a sensitivity line in the summary).
# single-layer codes whose failure only shows when a counterpart rejects/misreads the output:
BORDER_S = {("vllm-frontend.md","A4"),("vllm-frontend.md","C7"),
            ("other-frontends.md","A2"),("other-frontends.md","E1"),
            ("gateway-sdk.md","1"),("gateway-sdk.md","9"),("gateway-sdk.md","15"),("gateway-sdk.md","16"),
            ("gateway-sdk.md","21"),("gateway-sdk.md","30"),
            ("agent-frameworks.md","1"),("agent-frameworks.md","2"),("agent-frameworks.md","3"),
            ("agent-frameworks.md","4"),("agent-frameworks.md","6"),("agent-frameworks.md","10"),
            ("agent-frameworks.md","12"),("agent-frameworks.md","20"),("agent-frameworks.md","21"),
            ("agent-frameworks.md","22"),("agent-frameworks.md","25")}
# interaction codes where both sides sit inside one product (frontend code vs vendor template,
# one framework's delegation/compaction/fallback machinery):
BORDER_I = {("vllm-frontend.md","A1"),("vllm-frontend.md","A2"),("vllm-frontend.md","A10"),
            ("vllm-frontend.md","C1"),("other-frontends.md","B6"),
            ("gateway-sdk.md","27"),("gateway-sdk.md","44"),
            ("agent-frameworks.md","19"),("agent-frameworks.md","24"),("agent-frameworks.md","42")}

HEAD = re.compile(r"^### ([A-E]?\d+)\. (.+)$")

def parse_headings(fn):
    out = []
    for line in open(D + fn, encoding="utf-8"):
        m = HEAD.match(line.rstrip("\n"))
        if m:
            rid, rest = m.group(1), m.group(2)
            ref = rest.split(" — ")[0].replace("`", "").strip()
            if not ref.startswith("MoonshotAI/K2-Vendor-Verifier"):
                ref = re.split(r" \(| and PR ", ref)[0].strip()
            else:
                ref = "MoonshotAI/K2-Vendor-Verifier README"
            out.append((rid, ref))
    return out

records, errors = [], []
for fn in FILES:
    heads = parse_headings(fn)
    codes = C[fn]
    if [h[0] for h in heads] != [c[0] for c in codes]:
        errors.append(f"{fn}: id sequence mismatch\n  file : {[h[0] for h in heads]}\n  coded: {[c[0] for c in codes]}")
        continue
    for (rid, ref), c in zip(heads, codes):
        _, is_pr, loc, bnd, mt, mb, fault, st, second, imp, note = c
        if (loc == "I") != (bnd is not None):
            errors.append(f"{fn} {rid}: boundary/location inconsistent")
        if len(note.split()) > 15:
            errors.append(f"{fn} {rid}: note has {len(note.split())} words")
        records.append(OrderedDict([
            ("file", fn), ("id", rid), ("ref", ref), ("is_pr", is_pr),
            ("location", LOC[loc]), ("boundary", BND[bnd]),
            ("needs_multi_turn", mt), ("needs_model_behaviour", MB[mb]),
            ("needs_fault", fault), ("needs_streaming", ST[st]),
            ("needs_second_model", second), ("impact", IMP[imp]), ("note", note)]))
if errors:
    print("\n".join(errors)); sys.exit(1)

json.dump(records, open(D + "coding.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)

# ---------------------------------------------------------------- summary
N = len(records)
def pct(k, n=None):
    n = N if n is None else n
    return f"{k} ({100.0*k/n:.1f}%)" if n else f"{k}"
def s(v):
    return {True: "true", False: "false", None: "null"}.get(v, v) if isinstance(v, (bool, type(None))) else v

L = []
L.append("# Coding summary: agent -> gateway/SDK -> serving-frontend failure records")
L.append("")
L.append(f"Total coded: **N = {N}** full records "
         + ", ".join(f"{fn} {sum(r['file']==fn for r in records)}" for fn in FILES)
         + f". PRs: {sum(r['is_pr'] for r in records)}. "
         "One issue appears twice (openai-agents-python#4727: gateway-sdk 37 and agent-frameworks 9), coded identically, so 184 distinct issues.")
L.append("")
L.append("Coded from record text only (Patterns sections not used as evidence). Preliminary, single coder.")
L.append("")
L.append("## 1. Per-dimension counts")
ORDER = {
 "location": ["single-layer", "interaction", "unclear"],
 "boundary": list(v for v in BND.values() if v) + [None],
 "needs_multi_turn": [True, False, "unclear"],
 "needs_model_behaviour": list(MB.values()),
 "needs_fault": [True, False, "unclear"],
 "needs_streaming": list(ST.values()),
 "needs_second_model": [True, False],
 "impact": list(IMP.values()),
}
for dim, order in ORDER.items():
    cnt = Counter(r[dim] for r in records)
    assert set(cnt) <= set(order), (dim, set(cnt) - set(order))
    L.append("")
    L.append(f"### {dim}")
    L.append("| value | n | % of 185 |")
    L.append("|---|---:|---:|")
    for v in order:
        L.append(f"| {s(v)} | {cnt.get(v,0)} | {100.0*cnt.get(v,0)/N:.1f}% |")

L.append("")
L.append("### per file (location / silent share)")
L.append("| file | n | single-layer | interaction | unclear | multi-turn | silent impact |")
L.append("|---|---:|---:|---:|---:|---:|---:|")
for fn in FILES:
    rs = [r for r in records if r["file"] == fn]
    n = len(rs)
    L.append(f"| {fn} | {n} | {sum(r['location']=='single-layer' for r in rs)} | "
             f"{sum(r['location']=='interaction' for r in rs)} | {sum(r['location']=='unclear' for r in rs)} | "
             f"{sum(r['needs_multi_turn'] is True for r in rs)} | "
             f"{sum(r['impact'] in ('silent-wrong-action','silent-data-loss') for r in rs)} |")

L.append("")
L.append("## 2. Cross-tabs")
L.append("")
L.append("### (a) location x impact")
imps = list(IMP.values())
imps_used = [i for i in imps if any(r["impact"] == i for r in records)]
L.append("| location | " + " | ".join(imps_used) + " | total |")
L.append("|---|" + "---:|" * (len(imps_used) + 1))
for loc in ORDER["location"]:
    rs = [r for r in records if r["location"] == loc]
    L.append(f"| {loc} | " + " | ".join(str(sum(r["impact"] == i for r in rs)) for i in imps_used) + f" | {len(rs)} |")
L.append("| total | " + " | ".join(str(sum(r["impact"] == i for r in records)) for i in imps_used) + f" | {N} |")
L.append("")
L.append("Silent share by location: " + "; ".join(
    f"{loc} {pct(sum(r['impact'] in ('silent-wrong-action','silent-data-loss') for r in records if r['location']==loc), sum(r['location']==loc for r in records))}"
    for loc in ORDER["location"]))

inter = [r for r in records if r["location"] == "interaction"]
L.append("")
L.append(f"### (b) boundary, among location == interaction (n = {len(inter)})")
L.append("| boundary | n | % of interaction | of which silent | of which multi-turn |")
L.append("|---|---:|---:|---:|---:|")
for b in [v for v in BND.values() if v]:
    rs = [r for r in inter if r["boundary"] == b]
    L.append(f"| {b} | {len(rs)} | {100.0*len(rs)/len(inter):.1f}% | "
             f"{sum(r['impact'] in ('silent-wrong-action','silent-data-loss') for r in rs)} | "
             f"{sum(r['needs_multi_turn'] is True for r in rs)} |")

mt = [r for r in records if r["needs_multi_turn"] is True]
mb_spec = [r for r in records if r["needs_model_behaviour"] not in ("none", "unclear")]
mb_unc = [r for r in records if r["needs_model_behaviour"] == "unclear"]
ft = [r for r in records if r["needs_fault"] is True]
so = [r for r in records if r["needs_streaming"] == "stream-only"]
sm = [r for r in records if r["needs_second_model"] is True]
def anyof(r):
    return (r["needs_multi_turn"] is True or r["needs_model_behaviour"] not in ("none", "unclear")
            or r["needs_fault"] is True or r["needs_second_model"] is True)
a1 = [r for r in records if anyof(r)]
rest = [r for r in records if not anyof(r)]
rest_unc = [r for r in rest if r["needs_multi_turn"] == "unclear" or r["needs_model_behaviour"] == "unclear"]
a1s = [r for r in records if anyof(r) or r["needs_streaming"] == "stream-only"]
L.append("")
L.append("### (c) trigger requirements (share of all 185)")
L.append("| requirement | n | % |")
L.append("|---|---:|---:|")
L.append(f"| needs multi-turn (true) | {len(mt)} | {100.0*len(mt)/N:.1f}% |")
L.append(f"| needs a specific model behaviour (not none, not unclear) | {len(mb_spec)} | {100.0*len(mb_spec)/N:.1f}% |")
L.append(f"| ... counting the {len(mb_unc)} 'unclear' as non-none too | {len(mb_spec)+len(mb_unc)} | {100.0*(len(mb_spec)+len(mb_unc))/N:.1f}% |")
L.append(f"| needs a fault | {len(ft)} | {100.0*len(ft)/N:.1f}% |")
L.append(f"| stream-only | {len(so)} | {100.0*len(so)/N:.1f}% |")
L.append(f"| needs a second model | {len(sm)} | {100.0*len(sm)/N:.1f}% |")
L.append(f"| **at least one of {{multi-turn, specific model behaviour, fault, second model}}** | {len(a1)} | {100.0*len(a1)/N:.1f}% |")
L.append(f"| none of the four (plain single request, ordinary output, no fault, one model) | {len(rest)} | {100.0*len(rest)/N:.1f}% |")
L.append(f"| ... of those, with an 'unclear' on multi-turn or model behaviour | {len(rest_unc)} | {100.0*len(rest_unc)/N:.1f}% |")
L.append(f"| at least one of the four, or stream-only | {len(a1s)} | {100.0*len(a1s)/N:.1f}% |")
L.append("")
L.append("How many of the four conditions a record needs: " + ", ".join(
    f"{k}: {v}" for k, v in sorted(Counter(
        (r["needs_multi_turn"] is True) + (r["needs_model_behaviour"] not in ("none", "unclear"))
        + (r["needs_fault"] is True) + (r["needs_second_model"] is True) for r in records).items())))
L.append("")
L.append("Same shares within interaction / single-layer records:")
L.append("| subset | n | multi-turn | specific model behaviour | fault | stream-only | second model | >=1 of four |")
L.append("|---|---:|---:|---:|---:|---:|---:|---:|")
for loc in ORDER["location"]:
    rs = [r for r in records if r["location"] == loc]
    n = len(rs)
    L.append(f"| {loc} | {n} | {pct(sum(r in mt for r in rs), n)} | {pct(sum(r in mb_spec for r in rs), n)} | "
             f"{pct(sum(r in ft for r in rs), n)} | {pct(sum(r in so for r in rs), n)} | "
             f"{pct(sum(r in sm for r in rs), n)} | {pct(sum(anyof(r) for r in rs), n)} |")

sil = [r for r in records if r["impact"] in ("silent-wrong-action", "silent-data-loss")]
loud = [r for r in records if r["impact"] in ("session-poisoned", "single-request-error", "crash")]
hl = [r for r in records if r["impact"] == "hang-or-loop"]
oth = [r for r in records if r["impact"] in ("other", "unclear")]
L.append("")
L.append("### (d) silent vs loud impact")
L.append("| class | n | % |")
L.append("|---|---:|---:|")
L.append(f"| silent (silent-wrong-action {sum(r['impact']=='silent-wrong-action' for r in records)} + silent-data-loss {sum(r['impact']=='silent-data-loss' for r in records)}) | {len(sil)} | {100.0*len(sil)/N:.1f}% |")
L.append(f"| loud error (single-request-error {sum(r['impact']=='single-request-error' for r in records)} + session-poisoned {sum(r['impact']=='session-poisoned' for r in records)} + crash {sum(r['impact']=='crash' for r in records)}) | {len(loud)} | {100.0*len(loud)/N:.1f}% |")
L.append(f"| hang-or-loop | {len(hl)} | {100.0*len(hl)/N:.1f}% |")
L.append(f"| other | {len(oth)} | {100.0*len(oth)/N:.1f}% |")
L.append(f"| all non-silent (loud + hang-or-loop + other) | {N-len(sil)} | {100.0*(N-len(sil))/N:.1f}% |")
lp = [r for r in records if r["impact"] == "single-request-error" and "likely persists" in r["note"]]
sp = [r for r in records if r["impact"] == "session-poisoned"]
L.append("")
L.append(f"session-poisoned is coded only where the record states persistence: {len(sp)} ({100.0*len(sp)/N:.1f}%). "
         f"A further {len(lp)} single-request-error records are history-tied and deterministic (note says 'likely persists'), "
         f"so the upper bound is {len(sp)+len(lp)} ({100.0*(len(sp)+len(lp))/N:.1f}%).")
L.append(f"Multi-turn x silent: of the {len(mt)} multi-turn records, {sum(r in sil for r in mt)} are silent; "
         f"of the {N-len(mt)} others, {sum(r in sil for r in records if r not in mt)} are silent.")

nS = sum(r["location"] == "single-layer" for r in records)
nI = len(inter)
bs = sum((r["file"], r["id"]) in BORDER_S for r in records)
bi = sum((r["file"], r["id"]) in BORDER_I for r in records)
L.append("")
L.append("## 3. Coding rules that drive the numbers")
L.append("")
L.append("- **location.** single-layer = one component is wrong on ordinary input or against the common documented contract, fix is local "
         "(includes a framework that manufactures an orphan tool result, a gateway that leaks its own internal field, intra-frontend "
         "serializer/parser/engine-chunking bugs). interaction = the failure needs something specific about another layer: a client-specific "
         "history shape, a backend/template/model-specific rule, model text outside the parser's assumed format, render-vs-parse asymmetry, "
         "or history crossing models/agents. unclear = root cause disputed or unconfirmed.")
L.append(f"- **Sensitivity of location.** {bs} single-layer codes only fail when a counterpart rejects or misreads the output "
         f"(self-inflicted invalid history, strict-backend-only rejections); {bi} interaction codes have both sides inside one product "
         f"(server code vs vendor template; one framework's delegation/compaction/fallback). "
         f"Interaction share is {nI}/{N} = {100.0*nI/N:.1f}% as coded; range {100.0*(nI-bi)/N:.1f}% to {100.0*(nI+bs)/N:.1f}% if those are flipped.")
L.append("- **boundary.** 'frontend' is read as 'serving backend or provider API' in the gateway and framework files. "
         "Request-side mis-rendering inside a frontend (server normalization vs vendor template) is filed under client/gateway<->frontend-request.")
L.append("- **needs_multi_turn.** true only if the first response is fine or harmless and the failure needs replayed history (or accumulated "
         "history for trimming/overflow records). Corruption already visible in the first response is false even if an error follows one turn later.")
L.append("- **needs_model_behaviour.** a plain single tool call counts as 'none'. 'special-chars/in-band-markup-in-args' is also used when the "
         "markup is in content or reasoning (noted). Truncated output is coded 'long-output/truncation' and also needs_fault = true.")
L.append("- **needs_fault.** true for max_tokens/context overflow, upstream/tool/sub-agent errors, cancel, restart, max_turns exit. "
         "Not counted as faults: concurrent load, client-side trimming or compaction as normal operation, timing races, validation retries, load balancing.")
L.append("- **needs_streaming.** 'both/either' when the record says so or the defect is on the request/history side (before generation); "
         "'unclear' when the defect is on the response side and the record does not state the mode.")
L.append("- **impact.** one code per record, by the symptom the record leads with. Silent prompt corruption that shows up as quality loss is "
         "silent-data-loss. Malformed or lost tool calls are silent-data-loss; silent-wrong-action is kept for calls that execute wrongly "
         "(wrong args, phantom call, double execution). Request-level exceptions and aborted streams are single-request-error; crash is only a dead server process.")
L.append("")
unc = {dim: sum(r[dim] == "unclear" for r in records) for dim in
       ["location", "needs_multi_turn", "needs_model_behaviour", "needs_fault", "needs_streaming", "impact"]}
L.append("## 4. 'unclear' assigned")
L.append("")
L.append("| dimension | unclear |")
L.append("|---|---:|")
for k, v in unc.items():
    L.append(f"| {k} | {v} |")
L.append(f"| total cells | {sum(unc.values())} |")
L.append("")
L.append(f"Records with a note: {sum(bool(r['note']) for r in records)} of {N}.")

open(D + "coding-summary.md", "w", encoding="utf-8").write("\n".join(L) + "\n")
print("\n".join(L))
