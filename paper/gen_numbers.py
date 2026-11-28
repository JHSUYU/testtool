"""Generate numbers.tex and tab_*.tex: every number in the paper is a macro defined here from result files.

  python3 gen_numbers.py        (prints the macros that the .tex files use but this script does not define)
Sources:
  study/v4/analysis/results.json                     conversation-level issue study (V... macros)
  study/v3/analysis/results.json                     earlier sample; only its history-dependence counts are used
  /bulk/agent-serving/cp/conv_final.json             conversation matrix, grouped into findings (python -m conv.findings)
  /bulk/agent-serving/cp/conv_replay_findings.json   cross-backend replay (python -m conv.replay)
  paper/eval_manual.json                             numbers from manual steps, each with its provenance
"""
import collections
import glob
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CP = "/bulk/agent-serving/cp"
M = {}
RAW = set()


def put(name, value, raw=False):
    assert re.fullmatch(r"[A-Za-z]+", name), name
    M[name] = value
    if raw:
        RAW.add(name)


def num(n):
    return f"{n:,}".replace(",", "{,}") if isinstance(n, int) else str(n)


def pct(a, b, d=1):
    return f"{100 * a / b:.{d}f}" if b else "n/a"


def load(p, default=None):
    try:
        return json.load(open(p))
    except Exception:  # noqa
        return default


# ------------------------------------------------------------------ study v4
def study():
    r = load(os.path.join(ROOT, "study", "v4", "analysis", "results.json"))
    n = r["n_in"]
    put("VFetched", num(r["plan"]["fetched"])); put("VKept", num(r["plan"]["kept"])); put("VSampled", num(r["plan"]["sampled"]))
    put("VDouble", num(r["plan"]["double"])); put("VIn", num(n)); put("VRepos", str(len(r["by_repo"])))
    top2 = sorted(r["in_by_repo"].values(), reverse=True)[:2]
    put("VPctTopTwoRepos", pct(sum(top2), n, 0))
    put("VPctOutSingle", str(r["scope"]["pct"]["out-single"]))
    P = lambda dim, code: r[dim]["pct"].get(code, 0.0)
    for macro, code in (("Compaction", "compaction"), ("Resume", "resume"), ("Subagent", "subagent"), ("Replay", "replay"), ("Retry", "retry"),
                        ("Handoff", "handoff"), ("Switch", "model-switch"), ("Parallel", "parallel"), ("Long", "long-context")):
        assert code in r["situation"]["pct"], code
        put("VPct" + macro, str(P("situation", code)), raw=True)
    put("VPctTopFive", f"{sum(P('situation', c) for c in ('compaction', 'resume', 'subagent', 'replay', 'retry')):.1f}")
    put("VPctMultiAgent", str(r["derived"]["multi_agent_pct"]))
    put("VPctWedge", str(P("effect", "wedge"))); put("VPctLostWork", str(P("effect", "lost-work"))); put("VPctSilentCorr", str(P("effect", "silent-corruption")))
    put("VPctSilent", str(P("loud", "silent")))
    put("VPctAfterEvent", str(P("onset", "after-event"))); put("VPctAfterMany", str(P("onset", "after-many")))
    ko = r["known"]["onset"]["pct"]
    put("VPctAfterEventKnown", str(ko["after-event"])); put("VPctAfterManyKnown", str(ko["after-many"])); put("VPctSecondTurnKnown", str(ko["second-turn"]))
    put("VPctInvLog", str(P("invariant", "log"))); put("VPctInvAccept", str(P("invariant", "accept")))
    il = r["x"]["invariant_x_loud"]
    put("VPctLogSilent", pct(il["log"].get("silent", 0), sum(il["log"].values()), 0))
    put("VPctAcceptLoud", pct(il["accept"].get("loud", 0), sum(il["accept"].values()), 0))
    wp = r["x"]["effect_x_provider"]["wedge"]
    put("VPctWedgeProvider", pct(wp.get("yes", 0), wp.get("yes", 0) + wp.get("no", 0), 0))
    put("VPctScripted", str(r["known"]["scripted"]["pct"]["yes"]))
    for macro, code in (("Store", "store"), ("Orchestrate", "orchestrate"), ("Serialize", "serialize"), ("Translate", "translate")):
        put("VPctHop" + macro, str(P("hop", code)))
    sub = r["x"]["situation_x_invariant"]["subagent"]
    put("VSubagentN", str(sum(sub.values()))); put("VSubagentDelegation", str(sub.get("delegation", 0)))
    put("VPctCovered", str(r["derived"]["covered_invariants_pct"]))
    ag = r["agreement"]
    put("VKappaScope", f"{ag['scope(in/out)'][1]:.2f}")
    ks = [ag[d][1] for d in ("situation", "state_item", "hop", "effect", "loud", "onset", "provider_dependent", "scripted", "invariant")]
    put("VKappaMin", f"{min(ks):.2f}"); put("VKappaMax", f"{max(ks):.2f}")
    r3 = load(os.path.join(ROOT, "study", "v3", "analysis", "results.json"))
    sv, cl = r3["serving"]["needs_history"]["counts"].get("True", 0), r3["client"]["needs_history"]["counts"].get("True", 0)
    put("VThreeIn", num(r3["n_in"]["all"])); put("VThreeHist", num(sv + cl)); put("VServingHist", num(sv))


# ------------------------------------------------------------------ evaluation
ALLFW = [("langgraph", "LangGraph", "LG"), ("agents", "Agents SDK", "OA"), ("pydanticai", "Pydantic AI", "PA"), ("autogen", "AutoGen", "AG"),
         ("llamaindex", "LlamaIndex", "LI"), ("strands", "Strands", "ST"), ("haystack", "Haystack", "HS"), ("agno", "Agno", "AN"), ("adk", "Google ADK", "ADK"),
         ("smolagents", "smolagents", "SM"), ("semantickernel", "Semantic Kernel", "SK"), ("msagent", "MS Agent Framework", "MAF"), ("camel", "CAMEL", "CM"),
         ("crewai", "CrewAI", "CR"), ("griptape", "Griptape", "GT"), ("langroid", "Langroid", "LR"), ("agentscope", "AgentScope", "AS"),
         ("lcclassic", "LangChain classic", "LC"), ("ag2", "AG2", "A2"), ("qwenagent", "Qwen-Agent", "QA"), ("autogen02", "AutoGen 0.2", "A0"),
         ("anthropicsdk", "Anthropic SDK runner", "AR"), ("praisonai", "PraisonAI", "PR"), ("vercelai", "Vercel AI SDK", "VA"),
         ("openaiagentsjs", "Agents SDK (JS)", "OJ"), ("langgraphjs", "LangGraph.js", "LJ"), ("openainode", "OpenAI Node runTools", "ON")]
FW = [(k, n) for k, n, _ in ALLFW]            # narrowed in evaluation() to the frameworks that actually ran
ABBR = {k: a for k, _, a in ALLFW}
INV = ["accept", "log", "carry", "closure", "act", "delegate", "end"]
PLAIN = {"long-loop", "three-turns", "rich-then-more", "delegate", "delegate-parallel", "handoff"}      # scenarios without an injected fault
LEVEL = {"accept": "client", "log": "wire", "carry": "prompt", "closure": "prompt", "act": "script", "delegate": "script", "end": "script"}
GAP = "reasoning is not sent back within a tool loop"       # an interface gap of the chat dialect; reported, not counted
GAPS = {GAP, "a reasoning-only model turn disappears from the stored history"}     # the same gap seen in another scenario
CHAIN = os.path.join(ROOT, "chainprobe")


def prim(f):
    """The invariant a finding is filed under (a client that changes a turn breaks LOG first, and CLOSURE as a consequence)."""
    return next(i for i in ("accept", "delegate", "act", "end", "log", "carry", "closure") if i in f["invariants"])


def tex(s):
    return s.replace("_", "\\_").replace("&", "\\&").replace("%", "\\%").replace("#", "\\#")


def short(m):
    return (m.replace("own output is not reproduced in the next prompt (whitespace)", "own turn comes back with different white space")
             .replace("own output is not reproduced in the next prompt (re-spelled)", "own turn comes back re-spelled")
             .replace("part of the request never reaches the model", "part of the request is not rendered")
             .replace("rejects a history that clients built from server answers: ", "refuses a history built from server answers: ")
             .replace("an engine failure in mid-answer is not signalled: the stream ends as if the answer were complete", "engine failure in mid-stream is not signalled")
             .replace("closure:lost-arguments", "tool-call arguments are missing from the next prompt"))


def evaluation():
    d = load(CP + "/conv_final.json")
    if not d:
        return
    global FW
    ran = {k.split("@")[0].replace("+gw", "") for k in d["per_framework"]}
    FW = [(k, n) for k, n in FW if k in ran]
    put("KFrameworks", str(len(FW)))
    put("KFrameworkList", ", ".join(n for _, n in FW[:-1]) + " and " + FW[-1][1])
    man = load(os.path.join(HERE, "eval_manual.json"), {}) or {}
    excluded = set(tuple(x[:3]) for x in man.get("excluded_findings", []))        # (kind, owner, mechanism) judged in the audit not to be defects
    allf = [f for f in d["findings"] if (f["kind"], f["owner"], f["mechanism"]) not in excluded]
    rob = [f for f in allf if f["robust"]]
    docs = [f for f in rob if f.get("documented") and f["mechanism"] not in GAPS]
    gaps = [f for f in rob if f["mechanism"] in GAPS]
    F = [f for f in rob if not f.get("documented") and f["mechanism"] not in GAPS]
    # two zoo entries that serve the same model with different parser options share its template: one finding, not two
    model = d.get("models") or {}
    seen_tm, keep = set(), []
    for f in F:
        if f["kind"] in ("backend", "contract"):
            key = (f["kind"], model.get(f["owner"], f["owner"]), f["mechanism"])
            if key in seen_tm:
                continue
            seen_tm.add(key)
        keep.append(f)
    put("KSameModelDup", str(len(F) - len(keep)))
    F = keep
    echo_be = sorted({k.split("/")[0] for k in d["per_framework_topology"] if k.startswith("echo")})
    put("KConvs", num(d["conversations"])); put("KJobs", num(d["jobs"])); put("KModelCalls", num(d["model_calls"])); put("KRawViolations", num(d["raw_violations"]))
    put("KBackends", str(len(d.get("core_backends") or []) or 12)); put("KZoo", str(len(d.get("echo_backends") or d["backends"])))
    put("KClientVariants", str(len([k for k in d["per_framework"] if not k.startswith("echo")])))
    put("KGatewayConvs", num(sum(v for k, v in d["per_framework"].items() if k.endswith("+gw"))))
    put("KUnrobust", str(len(allf) - len(rob))); put("KExcludedAudit", str(len(excluded))); put("KGapFindings", str(len(gaps))); put("KGapFrameworks", str(len({f["owner"] for f in gaps}))); put("KDocumented", str(len(docs)))
    put("KAnomalies", str(len(d.get("faithful_client_anomalies") or [])))
    by = collections.Counter(f["kind"] for f in F)
    fwf = [f for f in F if f["kind"] == "framework"]
    bef = [f for f in F if f["kind"] == "backend"]
    put("KFwFindings", str(by["framework"])); put("KBackendFindings", str(by["backend"])); put("KContractFindings", str(by["contract"]))
    put("KAdapterFindings", str(by["adapter"])); put("KInteropFindings", str(by["interop"])); put("KMatrixFindings", str(len(F)))
    put("KGatewayFindings", str(by["gateway"]))
    put("KExcludedConvs", num(d.get("excluded_conversations", 0)))
    put("KExcludedCombos", str(len(d.get("excluded_combinations") or [])))
    put("KFallbackConvs", num(d["per_topology"].get("fallback", 0)))
    for macro, key in (("Single", "single"), ("Bounded", "single+compact"), ("Tool", "tool"), ("Handoff", "handoff"), ("Switch", "switch")):
        put("KTopo" + macro, num(d["per_topology"].get(key, 0)))
    put("KEchoConvs", num(sum(v for k, v in d["per_framework"].items() if k.startswith("echo"))))
    put("KServingFindings", str(by["backend"] + by["adapter"] + by["gateway"] + by["contract"] + by["interop"]))
    ws = [f for f in bef if "(whitespace)" in f["mechanism"]]
    put("KBackendWhitespace", str(len(ws))); put("KBackendContent", str(len(bef) - len(ws)))
    put("KBackendFormats", str(len({f["owner"] for f in bef})))
    put("KFwMechanisms", str(len({f["mechanism"] for f in fwf})))
    # ---- replay: (target, mechanism) pairs that the matrix has not already found on that format
    rep = d.get("replay") or load(CP + "/conv_replay_findings.json") or {"targets": {}, "findings": []}
    have_drop = {(f["owner"], f["mechanism"].split("(")[-1].rstrip(")")) for f in bef if "never reaches the model" in f["mechanism"]}
    have_rej = {f["owner"] for f in F if f["kind"] == "contract"}
    rf, seen_r = [], set()
    broken_echo = {x[2] for x in d.get("excluded_combinations") or [] if x[0].startswith("echo")}
    for f in rep["findings"]:
        if ("replay", f["target"], f["mechanism"]) in excluded or f["target"] in broken_echo:
            continue                    # audited out, or a format on which even plain conversations do not run as scripted
        key = (model.get(f["target"], f["target"]), f["mechanism"])
        if key in seen_r:
            continue
        seen_r.add(key)
        if f["mechanism"].startswith("drops ") and (f["target"], f["mechanism"][6:]) in have_drop:
            continue
        if f["mechanism"].startswith("rejects") and f["target"] in have_rej:
            continue
        rf.append(f)
    put("KReplayTargets", str(len(rep["targets"]))); put("KReplays", num(sum(a for a, _ in rep["targets"].values())))
    put("KReplayBad", num(sum(b for _, b in rep["targets"].values()))); put("KReplayFindings", str(len(rf)))
    kindof = lambda f: "accept" if f["mechanism"].startswith("rejects") else "carry" if f["mechanism"].startswith("drops") else "parse"
    for k in ("accept", "carry", "parse"):
        put("KReplay" + k.capitalize(), str(sum(kindof(f) == k for f in rf)))
    put("KFindings", str(len(F) + len(rf)))
    put("KReplayRaw", str(len(rep["findings"])))
    put("KSysReject", str(sum(f["mechanism"].startswith("rejects") and f["frameworks"] == ["pydanticai"] for f in rep["findings"])))
    for i in INV:
        put("KInv" + i.capitalize(), str(sum(prim(f) == i for f in F)))
    # ---- what a finding needs
    topos = lambda f: {t.split("+")[0] for t in f["topologies"]}
    put("KNeedFault", str(sum(not (set(f["scenarios"]) & PLAIN) for f in F)))
    put("KNeedTwoAgents", str(sum(not (topos(f) & {"single", "switch"}) for f in F)))
    put("KOnlySwitch", str(sum(topos(f) == {"switch"} for f in F)))
    put("KOnlyCross", str(sum(f["same_backend_runs"] == 0 for f in F)))
    put("KLaterTurn", str(sum((f["min_user_turn"] or 0) >= 1 for f in F)))
    put("KOnlyDialect", str(sum("chat" not in f["dialects"] for f in F)))
    put("KStreamOnly", str(sum(f["stream_modes"] == [True] for f in F)))
    lv = collections.Counter(LEVEL[prim(f)] for f in F)
    for k in ("client", "wire", "prompt", "script"):
        put("KLevel" + k.capitalize(), str(lv[k]))
    put("KPctNotClientVisible", pct(len(F) - lv["client"], len(F), 0))
    mech_fw = collections.defaultdict(dict)
    for f in fwf + gaps + docs:
        if f["kind"] == "framework":
            mech_fw[f["mechanism"]][f["owner"]] = f
    put("KAllFive", str(sum(len([1 for x in v.values() if not x.get("documented")]) == len(FW) for m, v in mech_fw.items() if m not in GAPS)))
    for k, name in FW:
        put("KFw" + re.sub("[^A-Za-z]", "", name), str(sum(f["owner"] == k for f in fwf)))
    put("KFwWithFinding", str(len({f["owner"] for f in fwf})))
    cnt = lambda prefix: str(len({f["owner"] for f in fwf if f["mechanism"].startswith(prefix)}))
    put("KLaunderFw", cnt("agent-as-tool hands")); put("KTruncExecFw", cnt("runs the tool calls of a response"))
    put("KRepairFw", cnt("completes cut-off")); put("KCutAnswerFw", cnt("cut-off tool-call markup"))
    put("KParallelDelegFw", cnt("delegation loses the task")); put("KTextDropFw", cnt("text that the model wrote next to a tool call"))
    put("KBuiltinDeleg", str(len([k for k, _ in FW if k in ("agents", "autogen", "strands", "haystack", "agno", "adk", "smolagents", "semantickernel", "msagent", "crewai", "griptape", "langroid", "ag2", "praisonai", "openaiagentsjs")])))

    # ---- table: framework findings (mechanism x framework; cell = number of formats on which it shows)
    order = {i: n for n, i in enumerate(INV)}
    rows = sorted(mech_fw.items(), key=lambda kv: (order[prim(next(iter(kv[1].values())))], -len(kv[1]), kv[0]))
    L = ["\\setlength{\\tabcolsep}{1.5pt}", "\\begin{tabular}{@{}lp{0.25\\textwidth}" + "c" * len(FW) + "@{}}", "\\toprule",
         "Inv. & Mechanism & " + " & ".join(ABBR[k] for k, _ in FW) + " \\\\", "\\midrule"]
    last = None
    for mech, per in rows:
        inv = prim(next(iter(per.values())))
        head = "\\inv{" + inv + "}" if inv != last else ""
        cells = []
        for k, _ in FW:
            if k not in per:
                cells.append("")
            else:
                mark = "$^\\ddagger$" if mech in GAPS else ("$^\\dagger$" if per[k].get("documented") else "")
                cells.append(str(len(per[k]["backends"])) + mark)
        L.append(f"{head} & {tex(mech)} & " + " & ".join(cells) + " \\\\")
        last = inv
    L += ["\\bottomrule", "\\end{tabular}"]
    open(os.path.join(HERE, "tab_fw.tex"), "w").write("\n".join(L) + "\n")

    # ---- table: serving side by mechanism
    grp = collections.defaultdict(list)
    for f in F:
        if f["kind"] in ("backend", "adapter", "interop", "contract", "gateway"):
            grp[(f["kind"], short(f["mechanism"]))].append(f)
    name = {"backend": "format", "adapter": "endpoint", "interop": "between", "contract": "contract", "gateway": "gateway"}
    dl = {"chat": "C", "responses": "R", "anthropic": "A"}
    L = ["\\setlength{\\tabcolsep}{3pt}", "\\begin{tabular}{@{}lp{0.47\\columnwidth}rll@{}}", "\\toprule", "Owner & Mechanism & \\# & Dial. & Class \\\\", "\\midrule"]
    for (kind, mech), fs in sorted(grp.items(), key=lambda kv: (["backend", "adapter", "gateway", "interop", "contract"].index(kv[0][0]), -len(kv[1]))):
        n = len(fs) if kind not in ("adapter", "gateway") else len({b for f in fs for b in f["backends"]})
        dia = "".join(dl[x] for x in ("chat", "responses", "anthropic") if any(x in f["dialects"] or x + "+gw" in f["dialects"] for f in fs))
        cls = "space" if "white space" in mech else ("refusal" if kind == "contract" or mech.startswith("rejects") else "content")
        mech = mech.replace("rejects: ", "refuses: ").replace("Kimi KN", "Kimi K3")
        own = name[kind] + (" (" + ",".join(sorted({dl[f["owner"]] for f in fs})) + ")" if kind == "adapter" else "")
        L.append(f"{own} & {tex(mech[:88])} & {n} & {dia} & {cls} \\\\")
    L += ["\\bottomrule", "\\end{tabular}"]
    open(os.path.join(HERE, "tab_server.tex"), "w").write("\n".join(L) + "\n")

    # ---- table: runs per client and topology (dialect variants summed)
    topo = ["single", "single+compact", "tool", "handoff", "switch", "fallback"]
    cell = lambda base, t: sum(v for k, v in d["per_framework_topology"].items()
                               if k.split("/")[0].replace("+gw", "").split("@")[0] == base and k.split("/")[1] == t)
    L = ["\\setlength{\\tabcolsep}{3pt}", "\\begin{tabular}{@{}l" + "r" * (len(topo) + 1) + "@{}}", "\\toprule",
         "Client & single & +bnd. & tool & h.-off & switch & fallb. & total \\\\", "\\midrule"]
    tot = [0] * len(topo)
    for k, nm in [("echo", "Faithful")] + FW:
        dias = sorted({(x.replace("+gw", "").split("@") + ["chat"])[1] for x in d["per_framework"] if x.replace("+gw", "").split("@")[0] == k})
        lab = ABBR.get(k, "Faithful client")
        c = [cell(k, t) for t in topo]
        tot = [a + b for a, b in zip(tot, c)]
        L.append(f"{lab} & " + " & ".join(num(x) if x else "--" for x in c) + f" & {num(sum(c))} \\\\")
    L += ["\\midrule", "Total & " + " & ".join(num(x) for x in tot) + f" & {num(sum(tot))} \\\\", "\\bottomrule", "\\end{tabular}"]
    open(os.path.join(HERE, "tab_runs.tex"), "w").write("\n".join(L) + "\n")

    # ---- table: replay by mechanism
    g = collections.defaultdict(lambda: [set(), 0])
    for f in rf:
        m = f["mechanism"]
        mm = re.search(r'"message":"([^"]*)', m)
        if m.startswith("rejects"):
            m = "refuses: " + (mm.group(1) if mm else m[9:])[:62]
        else:
            m = m.replace("drops ", "does not render ").replace("parse:call-after-history-not-returned", "a call after the history is not returned")
        g[(kindof(f), m)][0].add(f["target"]); g[(kindof(f), m)][1] += f["histories"]
    L = ["\\begin{tabular}{@{}p{0.66\\columnwidth}rr@{}}", "\\toprule", "Mechanism & Formats & Histories \\\\", "\\midrule"]
    rowsr = sorted(g.items(), key=lambda kv: (["accept", "carry", "parse"].index(kv[0][0]), -len(kv[1][0])))
    shown = rowsr[:12]
    for (k, m), (ts, n) in shown:
        L.append(f"{tex(m)} & {len(ts)} & {num(n)} \\\\")
    if len(rowsr) > len(shown):
        rest = rowsr[len(shown):]
        L.append(f"{len(rest)} further reasons & {len(set().union(*[x[1][0] for x in rest]))} & {num(sum(x[1][1] for x in rest))} \\\\")
    L += ["\\bottomrule", "\\end{tabular}"]
    open(os.path.join(HERE, "tab_replay.tex"), "w").write("\n".join(L) + "\n")

    # ---- table: clients (version, dialects, built-in delegation, conversations)
    ver = man.get("versions") or {}
    builtin = {"agents", "autogen", "strands", "haystack", "agno", "adk", "smolagents", "semantickernel", "msagent", "crewai", "griptape", "langroid", "ag2", "praisonai", "openaiagentsjs"}
    L = ["\\setlength{\\tabcolsep}{3pt}", "\\begin{tabular}{@{}llllr@{}}", "\\toprule", " & Framework (version) & Dial. & Deleg. & Conv. \\\\", "\\midrule"]
    for k, nm in FW:
        dias = sorted({(x.replace("+gw", "").split("@") + ["chat"])[1] for x in d["per_framework"] if x.replace("+gw", "").split("@")[0] == k})
        n = sum(v for x, v in d["per_framework"].items() if x.replace("+gw", "").split("@")[0] == k)
        L.append(f"{ABBR[k]} & {nm} {tex(ver.get(k, '').split(' / ')[0].replace('LangChain ', ''))} & C{''.join(dl[x] for x in ('responses', 'anthropic') if x in dias)} & "
                 f"{'built-in' if k in builtin else 'pattern'} & {num(n)} \\\\")
    L += ["\\bottomrule", "\\end{tabular}"]
    open(os.path.join(HERE, "tab_clients.tex"), "w").write("\n".join(L) + "\n")

    # ---- prior reports in the upstream trackers (read-only search; conv/UPSTREAM_MATCHES_*.json)
    up = []
    for part in ("A", "B"):
        up += load(os.path.join(CHAIN, "conv", f"UPSTREAM_MATCHES_{part}.json"), []) or []
    cur = {(f["owner"], f["mechanism"]) for f in F} | {(f["owner"], f["mechanism"]) for f in docs}
    upc = [u for u in up if (u.get("owner"), u.get("mechanism")) in cur]
    st = collections.Counter(u.get("status") for u in upc)
    put("KUpChecked", str(len(upc))); put("KUpOpen", str(st["reported-open"])); put("KUpFixed", str(st["reported-fixed"]))
    put("KUpReported", str(st["reported-open"] + st["reported-fixed"])); put("KUpDeclined", str(st["reported-declined"]))
    put("KUpRelated", str(st["related"])); put("KUpNotFound", str(st["not-found"]))
    put("KUpProjects", str(len({u["owner"] for u in upc if u.get("status") in ("reported-open", "reported-fixed")})))
    M["_upstream"] = dict(st)

    # ---- token-limit findings reproduced with the output of real models (python -m conv.realcut)
    rc = load(CP + "/conv_realcut.json", {}) or {}
    conf = {(c["client"], c["what"]): set(c["formats"]) for c in rc.get("confirmed", [])}
    FAMILY = {"runs the tool calls of a response that was cut by the token limit": ("a cut call was executed", lambda b: "gemma4" in b),
              "completes cut-off tool-call arguments itself and runs the tool": ("a cut call was executed", lambda b: bool(b - {"gemma4"})),
              "cut-off tool-call markup is returned as the final answer": ("the cut output was returned as the answer", bool),
              "cut-off tool-call arguments are replaced in the history that is sent back (the call is not run)": ("cut arguments were rewritten in history", bool),
              "after a failed turn, later turns of the session keep failing in the client": ("a later turn failed in the client", bool)}
    fam = [f for f in fwf if f["mechanism"] in FAMILY]
    real = [f for f in fam if FAMILY[f["mechanism"]][1](conf.get((f["owner"], FAMILY[f["mechanism"]][0]), set()))]
    put("KRealFamily", str(len(fam))); put("KRealConfirmed", str(len(real))); put("KRealReplays", num(rc.get("exact_replays", 0)))
    put("KRealModels", str(len(rc.get("models", [])))); put("KRealClients", str(len([c for c in rc.get("clients", []) if c != "echo"])))
    put("KRealCalls", num(rc.get("with_real_call", 0))); put("KRealCombos", num(rc.get("combinations", 0)))
    M["_real"] = {"family": len(fam), "confirmed": len(real), "missing": sorted((f["owner"], f["mechanism"][:30]) for f in fam if f not in real)}

    # ---- truncation probe, determinism, size of the tool
    tp = load(CP + "/conv_truncprobe.json", {}) or {}
    core = d.get("core_backends") or list(tp)
    tp = {k: v for k, v in tp.items() if k in core}
    comp = [b for b, v in tp.items() if any(v.get(k, {}).get("valid_args") for k in ("lead/n", "helper/n"))]
    empt = [b for b, v in tp.items() if any(v.get(k, {}).get("valid_args") and [a for _, a in v[k]["calls"]] == ["{}"] for k in ("lead/n", "helper/n"))]
    part = [b for b, v in tp.items() if any(v.get(k, {}).get("returns_call") and not v[k]["valid_args"] for k in ("lead/s", "helper/s"))]
    put("KTruncComplete", str(len(comp))); put("KTruncEmptyArgs", str(len(empt))); put("KTruncStreamPartial", str(len(part)))
    det = load(CP + "/conv_determinism.json", {}) or {}
    put("KDetJobs", num(det.get("jobs", 0))); put("KDetSame", num(det.get("same", 0))); put("KDetDiff", num(det.get("jobs", 0) - det.get("same", 0)))
    nconv = 0
    for name in det.get("results", {}):
        try:
            nconv += sum(1 for l in open(f"{CP}/conv/{name}.jsonl") if '"violations"' in l)
        except Exception:  # noqa
            pass
    put("KDetConvs", num(nconv))
    loc = 0
    for fn in glob.glob(os.path.join(CHAIN, "conv", "*.py")) + [os.path.join(CHAIN, x) for x in ("puppet_vllm.py", "core.py", "backends.py")]:
        loc += sum(1 for l in open(fn) if l.strip() and not l.strip().startswith("#"))
    put("KLoc", num(round(loc, -2)))
    tm = d.get("timing") or {}
    if tm:
        put("KMatrixMinutes", str(round(tm["wall_seconds"] / 60))); put("KSecPerConv", f"{tm['job_seconds'] / max(1, d['conversations']):.1f}")
    for k, v in (man.get("macros") or {}).items():
        put(k, v)
    M["_summary"] = {"counted": len(F), "by": dict(by), "replay_new": len(rf), "gaps": len(gaps), "documented": len(docs), "unrobust": len(allf) - len(rob)}


study()
evaluation()
tex_all = "".join(open(os.path.join(HERE, f)).read() for f in ("paper.tex", "sec_eval.tex", "sec_tail.tex") if os.path.exists(os.path.join(HERE, f)))
used = set(re.findall(r"\\([VK][A-Z][A-Za-z]+)", tex_all))
missing = sorted(u for u in used if u not in M and not (u.endswith("Raw") and u[:-3] in M))
with open(os.path.join(HERE, "numbers.tex"), "w") as f:
    f.write("% generated by gen_numbers.py -- do not edit\n")
    for k, v in sorted(M.items()):
        if not k.startswith("_"):
            f.write(f"\\newcommand{{\\{k}}}{{{v}\\xspace}}\n")
            if k in RAW:
                f.write(f"\\newcommand{{\\{k}Raw}}{{{v}}}\n")
    for k in missing:
        f.write(f"\\newcommand{{\\{k}}}{{\\textbf{{??}}\\xspace}}\n")
print("defined", len([k for k in M if not k.startswith("_")]), "macros; MISSING:", missing)
print("unused:", sorted(k for k in M if not k.startswith("_") and k not in used))
print("summary:", M.get("_summary"), "upstream:", M.get("_upstream"))
print("real:", M.get("_real"))
