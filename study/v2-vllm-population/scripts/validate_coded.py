import json, sys, collections
b = json.load(open(sys.argv[1])); r = json.load(open(sys.argv[2]))
assert isinstance(b, list) and len(b) == 72 and isinstance(r, list) and len(r) == 100
V = {"location": {"single-layer","interaction","unclear"},
 "boundary": {None,"framework<->gateway/sdk","client/gateway<->frontend-request","frontend-response<->client","template<->parser","model-output<->parser","agent<->agent","other"},
 "needs_multi_turn": {True, False, "unclear"},
 "needs_model_behaviour": {"none","parallel-calls","reasoning/thinking","text-plus-call","special-chars/in-band-markup-in-args","empty/zero-arg/null-args","malformed-or-unexpected-format","long-output/truncation","other","unclear"},
 "needs_fault": {True, False}, "needs_streaming": {"stream-only","nonstream-only","both/either","unclear"},
 "needs_second_model": {True, False},
 "impact": {"silent-wrong-action","silent-data-loss","session-poisoned","single-request-error","hang-or-loop","crash","other","unclear"}}
IN = {"ref","in_scope","location","boundary","needs_multi_turn","needs_model_behaviour","needs_fault","needs_streaming","needs_second_model","impact","note","component","model_family","client","trigger"}
for x in b:
    assert isinstance(x["in_scope"], bool)
    if x["in_scope"]:
        assert set(x) == IN, (x["ref"], set(x) ^ IN)
        for k, al in V.items():
            assert any(x[k] is a or (isinstance(a, str) and x[k] == a) for a in al), (x["ref"], k, x[k])
        assert len(x["trigger"].split()) <= 25 and len(x["note"].split()) <= 15
    else:
        assert set(x) == {"ref","in_scope","why_out"} and len(x["why_out"].split()) <= 8
AREAS = {"frontend-chain","engine-core","model-support/loading","install/build/hardware","structured-output","other"}
for x in r:
    assert set(x) == {"ref","area","agentic"} and x["area"] in AREAS and isinstance(x["agentic"], bool)
print("OK", collections.Counter(x["in_scope"] for x in b), collections.Counter(x["area"] for x in r), sum(x["agentic"] for x in r))
