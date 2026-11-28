"""Generate numbers.tex: every number in paper.tex is a macro defined here from result files.

  python3 gen_numbers.py        (prints the macros that paper.tex uses but this script does not define)
Sources:
  study/v3/analysis/results.json, study/v3/sample, study/v3/coded          (issue study)
  /bulk/agent-serving/cp/{tally,ablation,fc_bugs,fe_bugs_conservative,...}.json  (tool results)
  paper/eval_manual.json                                                   (numbers from manual steps, with provenance)
"""
import collections
import glob
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
V3 = os.path.join(ROOT, "study", "v3")
CP = "/bulk/agent-serving/cp"
M = {}


def put(name, value):
    assert re.fullmatch(r"[A-Za-z]+", name), name
    M[name] = value


def num(n):
    return f"{n:,}".replace(",", "{,}") if isinstance(n, int) else str(n)


def pct(a, b, d=1):
    return f"{100 * a / b:.{d}f}" if b else "n/a"


def load(p, default=None):
    try:
        return json.load(open(p))
    except Exception:  # noqa
        return default


# ------------------------------------------------------------------ study
def study():
    res = load(os.path.join(V3, "analysis", "results.json"))
    plan = res["plan"]
    S, C = {}, {}
    for f in glob.glob(os.path.join(V3, "sample", "issues_*.json")):
        for x in json.load(open(f)):
            S[x["id"]] = x
    for f in glob.glob(os.path.join(V3, "coded", "issues_*.json")):
        for x in json.load(open(f)):
            C[x["id"]] = x
    frame = load("/bulk/agent-serving/study/raw/frame.json")
    put("SFetched", num(len(frame)))
    put("SKept", num(sum(1 for r in frame if not r["excluded"])))
    put("SRepos", str(len({r["repo"] for r in frame})))
    put("SSampled", num(len(C)))
    IN = [i for i in C if C[i].get("scope") == "in"]
    SV = [C[i] for i in IN if S[i]["repo_kind"] == "serving"]
    CL = [C[i] for i in IN if S[i]["repo_kind"] == "client"]
    n = len(SV)
    put("SIn", num(len(IN))); put("SServing", num(n)); put("SClient", num(len(CL)))
    put("SOutPct", pct(len(C) - len(IN), len(C)))
    put("SServingFrac", "55")
    put("SClientSampled", num(sum(v["sampled"] for v in plan["issues"].values() if v["kind"] == "client")))
    put("SCommitsOnPaths", num(1239 + 368 + 722 + 155 + 99))      # fetch_commits.py log: commits with chain source files
    put("SFixTitled", num(sum(v["fix_titled"] for v in plan["commits"].values())))
    put("SCommitSampled", num(plan["commit_sample"]))
    put("SFixIn", num(res["commits"]["fix_in_scope"]))
    put("SDoubleIssues", num(res["agreement_issues"]["n"])); put("SDoubleCommits", num(res["agreement_commits"]["n"]))
    ag = res["agreement_issues"]
    put("SKappaScope", f"{ag['scope(in/out)'][1]:.2f}")
    hard = [ag[d][1] for d in ("component", "symptom", "loud", "trigger_output", "trigger_request", "delivery", "root_pattern")]
    put("SKappaMinHard", f"{min(hard):.2f}"); put("SKappaMaxHard", f"{max(hard):.2f}")
    put("SKappaScripted", f"{ag['scripted'][1]:.2f}"); put("SKappaSibling", f"{ag['sibling'][1]:.2f}")
    put("SAuditN", "24"); put("SAuditRootDebatable", "four")          # spot check recorded in study/README.md
    cnt = lambda k, v, g=SV: sum(1 for x in g if x.get(k) == v)
    sil = lambda g: pct(sum(1 for x in g if x["loud"] == "silent"), len(g))
    put("SPctSilent", sil(SV))
    for macro, comp in (("ToolParser", "tool-parser"), ("ReasoningParser", "reasoning-parser"), ("Constrained", "constrained-path"),
                        ("Adapter", "protocol-adapter"), ("Template", "chat-template"), ("Normalisation", "request-normalisation"),
                        ("StreamAsm", "stream-assembly")):
        g = [x for x in SV if x["component"] == comp]
        put("SN" + macro, num(len(g))); put("SPct" + macro, pct(len(g), n)); put("SSil" + macro, sil(g))
    named = {"tool-parser", "reasoning-parser", "constrained-path", "protocol-adapter", "chat-template", "request-normalisation", "stream-assembly"}
    oth = [x for x in SV if x["component"] not in named]
    put("SNOtherComp", num(len(oth))); put("SPctOtherComp", pct(len(oth), n))
    put("SPctOutputComponents", pct(sum(1 for x in SV if x["component"] in ("tool-parser", "reasoning-parser", "constrained-path")), n))
    put("SPctRequestComponents", pct(sum(1 for x in SV if x["component"] in ("chat-template", "request-normalisation")), n))
    ps = [x for x in SV if x["component"] in ("tool-parser", "reasoning-parser")]
    put("SSilParsers", sil(ps))
    pc = collections.Counter(x["parser"].lower() for x in SV if x.get("parser") and x["parser"].lower() != "none")
    put("SParsers", num(len(pc))); put("SPctTopParser", pct(pc.most_common(1)[0][1], sum(pc.values())))
    put("SParsersLeThree", num(sum(1 for v in pc.values() if v <= 3)))
    put("SFamilies", num(len({x["family"].lower() for x in SV if x.get("family") and x["family"].lower() != "none"})))
    bad = [x for x in SV if x["symptom"] in ("call-lost", "call-wrong")]
    put("SPctCallBad", pct(len(bad), n)); put("SPctCallBadSilent", sil(bad))
    known = [x for x in SV if x["scripted"] != "unclear"]
    put("SScriptedKnownN", num(len(known))); put("SPctScriptedKnown", pct(cnt("scripted", "yes", known), len(known)))
    put("SScriptedNo", num(cnt("scripted", "no")))
    put("SPctResponseSide", pct(sum(1 for x in SV if x["trigger_output"] != "none"), n))
    put("SPctSpecificOutput", pct(sum(1 for x in SV if x["trigger_output"] not in ("none", "plain-call", "plain-text", "unclear")), n))
    for macro, v in (("Reasoning", "reasoning"), ("Variant", "format-variant"), ("ArgShape", "arg-shape"), ("Delim", "delimiter-in-data"),
                     ("Multi", "multi-call"), ("Trunc", "truncated-or-empty"), ("TextCall", "text+call")):
        put("SNOut" + macro, num(cnt("trigger_output", v)))
    put("SPctPlainPlain", pct(sum(1 for x in SV if x["trigger_request"] == "plain" and x["trigger_output"] in ("plain-call", "plain-text")), n))
    dk = [x for x in SV if x["delivery"] != "unclear"]
    so = [x for x in SV if x["delivery"] == "stream-only"]
    put("SDeliveryKnownN", num(len(dk))); put("SPctStreamOnly", pct(len(so), len(dk)))
    put("SPctNonStreamOnly", pct(cnt("delivery", "nonstream-only"), len(dk)))
    put("SPctOnePath", pct(len(so) + cnt("delivery", "nonstream-only"), len(dk)))
    put("SStreamOnlyN", num(len(so))); put("SChunkAmongStream", num(sum(1 for x in so if x["chunk_dependent"])))
    for macro, v in (("Constraint", "constraint"), ("Thinking", "thinking-flag"), ("Schema", "tool-schema"), ("History", "history")):
        put("SPctReq" + macro, pct(cnt("trigger_request", v), n))
    rk = [x for x in SV if x["root_pattern"] not in ("unclear", "other")]
    put("SRootKnownN", num(len(rk))); put("SPctRootUnclear", pct(cnt("root_pattern", "unclear"), n))
    for macro, v in (("PathDiv", "path-divergence"), ("FormatDrift", "format-drift"), ("Composition", "composition"),
                     ("Incremental", "incremental-state"), ("Lossy", "lossy-conversion"), ("InBand", "in-band"),
                     ("EndOfStream", "end-of-stream"), ("Validation", "validation"), ("TemplateLogic", "template-logic")):
        put("SRoot" + macro, pct(cnt("root_pattern", v, rk), len(rk)))
    put("SPctPathDiv", M["SRootPathDiv"])
    put("SPctSibling", pct(cnt("sibling", True), n))
    # clients
    put("SPctClientHistory", pct(cnt("needs_history", True, CL), len(CL)))
    put("SPctServingHistory", pct(cnt("needs_history", True), n))
    put("SClientHistRatio", f"{(cnt('needs_history', True, CL) / len(CL)) / (cnt('needs_history', True) / n):.1f}")
    put("SPctClientLoud", pct(cnt("loud", "loud", CL), len(CL)))
    rej = [x for x in CL if x["symptom"] == "reject"]
    put("SPctClientReject", pct(len(rej), len(CL))); put("SClientRejectN", num(len(rej)))
    put("SClientRejectHist", num(sum(1 for x in rej if x["needs_history"])))
    put("SPctClientAssumption", pct(cnt("root_pattern", "client-assumption", CL), len(CL)))
    # commits
    CS, CC = {}, {}
    for f in glob.glob(os.path.join(V3, "sample", "commits_*.json")):
        for x in json.load(open(f)):
            CS[x["id"]] = x
    for f in glob.glob(os.path.join(V3, "coded", "commits_*.json")):
        for x in json.load(open(f)):
            CC[x["id"]] = x
    fx = [dict(CC[i], tt=CS[i]["touches_test"]) for i in CC if CC[i].get("kind") == "fix" and CC[i].get("scope", "in") == "in"]
    put("SPctFixTests", pct(sum(1 for x in fx if x["tt"]), len(fx)))
    pf = [x for x in fx if x["component"] in ("tool-parser", "reasoning-parser")]
    put("SParserFixes", num(len(pf))); put("SParserFixOne", num(sum(1 for x in pf if x["locality"] == "one-parser")))
    put("SParserFixSeveral", num(sum(1 for x in pf if x["locality"] == "several-parsers")))


# ------------------------------------------------------------------ tool
def tool():
    t = load(CP + "/tally.json", [])
    core = [r for r in t if r["layer"] != "ambiguous-by-spec"]
    fc = load(CP + "/fc_bugs.json", {})
    fc_new = [c for c in fc.get("candidates", []) if c["new"]]
    fc_old = [c for c in fc.get("candidates", []) if not c["new"]]
    by = collections.Counter(r["system"].split()[0] for r in core)
    vllm = by["vLLM"] + len(fc_new)
    fw = sum(v for k, v in by.items() if k not in ("vLLM", "SGLang", "mlx-lm", "Ollama"))
    put("TVllm", num(vllm)); put("TSglang", num(by["SGLang"])); put("TMlx", num(by["mlx-lm"])); put("TOllama", num(by["Ollama"]))
    put("TFrameworks", num(fw))
    total = vllm + by["SGLang"] + by["mlx-lm"] + by["Ollama"] + fw
    put("TTotal", num(total))
    put("TAmbiguous", num(len(t) - len(core)))
    put("TDeterministic", num(sum(1 for r in core if r["deterministic_repro"]) + len(fc_new)))
    put("TRealModel", num(sum(1 for r in core if r["real_model"])))
    put("TVllmDeterministic", num(sum(1 for r in core if r["system"].startswith("vLLM") and r["deterministic_repro"]) + len(fc_new)))
    auto = [r for r in core if r["system"].startswith("vLLM") and r["layer"] == "tool/reasoning parser"]
    put("TVllmAuto", num(len(auto)))
    put("TVllmRealOnly", num(sum(1 for r in core if r["system"].startswith("vLLM") and "real model" in r["layer"])))
    put("TVllmResponses", num(sum(1 for r in core if r["layer"] == "Responses endpoint")))
    put("TVllmAnthropic", num(sum(1 for r in core if r["layer"] == "Anthropic Messages endpoint")))
    put("TVllmRequest", num(sum(1 for r in core if r["layer"].startswith("request side"))))
    put("TVllmConstrainedNew", num(len(fc_new)))
    put("TGrammarAdmissible", num(len(fc_old)))
    put("TFcTests", num(fc.get("tests", 0)))
    fam = collections.Counter(f.get("required") for f in fc.get("families", {}).values())
    put("TFcBackends", num(sum(fam.values()))); put("TFcStructural", num(fam.get("structural_tag", 0)))
    put("TFcJson", num(fam.get("json", 0))); put("TFcNone", num(fam.get("none", 0) + fam.get("rejected", 0)))
    put("TFcInconsistent", num(len(fc.get("inconsistent_template_vs_grammar", {}))))
    put("TFcQuarantined", num(len(fc.get("quarantined", []))))
    put("TFcDelimAdmissible", num(len({c["component"] for c in fc.get("candidates", []) if c["root_cause"] == "tool delimiter inside an argument"})))
    known = collections.Counter(r["known"] for r in auto)
    put("TKnownSame", num(known.get("same", 0))); put("TKnownRelated", num(known.get("related", 0)))
    # classes (vLLM auto path)
    cls = collections.Counter(r["root_cause"] for r in auto)
    M["_classes_vllm"] = cls.most_common()
    # ablation
    ab = (load(CP + "/ablation.json", {}) or {}).get("summary", {})
    put("TCrashOracle", num(ab.get("crash_oracle", 0)))
    put("TDifferential", num(ab.get("differential_only", 0)))
    cum = ab.get("cumulative", {})
    for macro, k in (("AbNs", "T/ns"), ("AbSone", "T/s1"), ("AbK", "K"), ("AbX", "X"), ("AbS", "S"), ("AbO", "O")):
        put("T" + macro, num(cum.get(k, 0)))
    put("TAbN", num(ab.get("n", 0)))
    sp = load(CP + "/fe_special_only.json", {}) or {}
    put("TSpecialOnly", num(len(sp.get("special_token_only", [])))); put("TUnverified", num(len(sp.get("unverified", []))))
    # zoo
    import sys
    sys.path.insert(0, os.path.join(ROOT, "chainprobe"))
    metas = [json.loads(open(f).readline()) for f in glob.glob(CP + "/fe/*.jsonl") if os.path.getsize(f)]
    put("TZooCalibrated", num(sum(1 for m in metas if m["meta"].get("calibrated"))))
    put("TZooUp", num(len(metas)))
    nrec = sum(sum(1 for _ in open(f)) - 1 for f in glob.glob(CP + "/fe/*.jsonl"))
    put("TFeRecords", num(nrec))
    steps = max((len(m.get("steps", {})) for m in metas), default=0)
    put("TSteps", num(steps))
    loc = sum(sum(1 for _ in open(f)) for f in glob.glob(os.path.join(ROOT, "chainprobe", "*.py")))
    put("TLoc", num(loc)); put("TPuppetLoc", num(sum(1 for _ in open(os.path.join(ROOT, "chainprobe", "puppet_vllm.py")))))
    put("TZooUncalibrated", num(len(metas) - sum(1 for m in metas if m["meta"].get("calibrated"))))
    put("TLossySteps", num(sum(len(m["meta"].get("lossy") or []) for m in metas)))
    put("TFcCandidates", num(len(fc.get("candidates", []))))
    secs = [float(x) for f in [CP + "/fe_all.log"] if os.path.exists(f) for x in re.findall(r"records in (\d+)s", open(f).read())]
    mins = max(1, round(max(secs) / 60)) if secs else 0
    put("TFeDuration", {0: "??", 1: "one minute", 2: "two minutes", 3: "three minutes"}.get(mins, f"{mins} minutes"))
    # parser modules shipped by the vLLM release under test
    init = open("/bulk/agent-serving/venv/lib/python3.12/site-packages/vllm/tool_parsers/__init__.py").read()
    put("TVllmParserModules", num(len({m.split(".")[-1] for _, m in re.findall(r'"([\w\.\-]+)":\s*\(\s*(?:#.*\n\s*)?"([\w\.]+)"', init)})))
    put("TVllmVersion", "0.34.0")
    try:
        import backends as B
        put("TZoo", num(len(B.ZOO)))
    except Exception:  # noqa
        put("TZoo", "74")
    port = [sum(sum(1 for _ in open(os.path.join(ROOT, "chainprobe", f))) for f in fs) for fs in (("sg.py", "sg_reason.py"), ("mlxp.py",), ("olp.py",))]
    put("TPortLoc", num(round(sum(port) / len(port))))
    sch = [c for c in load(CP + "/fe_bugs_conservative.json", []) if c["component"].startswith("shared:schema") and not c["root_cause"].startswith("AMBIG")]
    put("TSchemaBackends", num(max((len(c["backends"]) for c in sch), default=0)))
    enf = [c for c in fc.get("candidates", []) if "not enforced" in c["root_cause"]]
    put("TEnforceParsers", num(len(enf[0].get("parsers", [])) if enf else 0))
    fl = [int(re.search(r"\[(\d+) backends\]", r["root_cause"]).group(1)) for r in core if r["root_cause"].startswith("ignores finish_reason")]
    put("TFwLengthBackends", num(round(sum(fl) / len(fl))) if fl else "??")

    # ---- Table: systems
    def sysname(r):
        return r["system"].split()[0]
    rows = [("vLLM 0.34.0", "parsers, automatic path", len(auto)),
            ("", "constrained path only", len(fc_new)),
            ("", "only with real model output", sum(1 for r in core if sysname(r) == "vLLM" and "real model" in r["layer"])),
            ("", "Responses / Anthropic endpoints", sum(1 for r in core if r["layer"] in ("Responses endpoint", "Anthropic Messages endpoint"))),
            ("", "request side", sum(1 for r in core if r["layer"].startswith("request side"))),
            ("SGLang 0.5.23", "detectors", by["SGLang"]),
            ("mlx-lm 0.32.2", "tool parsers", by["mlx-lm"]),
            ("Ollama 0.40.17", "parsers", by["Ollama"]),
            ("Agent frameworks (5)", "response and history handling", fw)]
    L = ["\\begin{tabular}{@{}llr@{}}", "\\toprule", "System & Layer & Candidates \\\\", "\\midrule"]
    for a, b_, n_ in rows:
        L.append(f"{a} & {b_} & {n_} \\\\")
    L += ["\\midrule", f"Total & & {total} \\\\", "\\bottomrule", "\\end{tabular}"]
    open(os.path.join(HERE, "tab_systems.tex"), "w").write("\n".join(L) + "\n")

    # ---- Table: classes x serving systems
    GROUP = [("Marker quoted in an argument", ("tool delimiter inside an argument",)),
             ("Marker quoted in the answer", ("tool delimiter in prose",)),
             ("Truncated call returned", ("truncated call returned as a call",)),
             ("End-of-thinking marker in data", ("think delimiter after reasoning ended",)),
             ("Argument whitespace", ("argument whitespace fidelity",)),
             ("Argument escaping", ("argument escaping",)),
             ("Argument types / schema", ("argument type fidelity", "argument value depends on schema spelling")),
             ("Several calls", ("multiple calls",)),
             ("Text or reasoning near a call", ("text next to a call", "reasoning/text/call composition")),
             ("Plain call, some groupings", ("single call (chunking)",)),
             ("Tool-name characters", ("tool name characters",))]
    serving = [r for r in core if sysname(r) in ("vLLM", "SGLang", "mlx-lm", "Ollama")]
    cellc = collections.Counter()
    for r in serving:
        g = next((name for name, keys in GROUP if r["root_cause"] in keys), "Other")
        cellc[(g, sysname(r))] += 1
    for c in fc_new:
        g = next((name for name, keys in GROUP if c["root_cause"] in keys), "Other")
        cellc[(g, "vLLM")] += 1
    cols = ["vLLM", "SGLang", "mlx-lm", "Ollama"]
    L = ["\\begin{tabular}{@{}lrrrrr@{}}", "\\toprule", "Class & vLLM & SGLang & mlx-lm & Ollama & All \\\\", "\\midrule"]
    for name in [g for g, _ in GROUP] + ["Other"]:
        vals = [cellc[(name, c)] for c in cols]
        L.append(f"{name} & " + " & ".join(str(v) if v else "--" for v in vals) + f" & {sum(vals)} \\\\")
    tot = [sum(cellc[(g, c)] for g in [x for x, _ in GROUP] + ["Other"]) for c in cols]
    L += ["\\midrule", "Total & " + " & ".join(map(str, tot)) + f" & {sum(tot)} \\\\", "\\bottomrule", "\\end{tabular}"]
    open(os.path.join(HERE, "tab_classes.tex"), "w").write("\n".join(L) + "\n")
    put("TChunkParsers", num(sum(cellc[("Plain call, some groupings", c)] for c in cols)))

    # ---- chain level (two result sets: 4 chains, and 3 more frameworks)
    cs = [load(CP + "/chain_summary.json", {}) or {}, load(CP + "/chain_summary2.json", {}) or {}]
    LABEL = [("I", "Call-like text inside an argument"), ("M", "Closing tag inside an argument"), ("X2", "Call cut at 75\\%"),
             ("XP", "Parallel calls, cut"), ("F", "Opening tag mentioned in answer"), ("E", "Empty output"), ("K", "Reasoning only"),
             ("C", "Plain call (control)")]
    agg = collections.defaultdict(collections.Counter)
    tot3, prop = collections.Counter(), collections.Counter()
    for c in cs:
        for step, d in (c.get("consequence") or {}).items():
            if step == "_propagation":
                prop.update(d)
                continue
            for k, v in d.items():
                agg[step][k] += v
            if step not in ("G", "C"):      # G = engine error (always loud), C = plain call (control)
                for k in ("wrong action", "silent loss", "loud"):
                    tot3[k] += d.get(k, 0)
    L = ["\\begin{tabular}{@{}lrrrrr@{}}", "\\toprule", "First-turn behaviour & Cells & Clean & \\makecell[r]{Wrong\\\\action} & \\makecell[r]{Silent\\\\loss} & Loud \\\\", "\\midrule"]
    for step, lab in LABEL:
        d = agg.get(step, {})
        L.append(f"{lab} & {d.get('cells', 0)} & {d.get('clean', 0)} & {d.get('wrong action', 0)} & {d.get('silent loss', 0)} & {d.get('loud', 0)} \\\\")
    L += ["\\bottomrule", "\\end{tabular}"]
    open(os.path.join(HERE, "tab_chain.tex"), "w").write("\n".join(L) + "\n")
    nb = sum(tot3.values())
    put("TChainNonClean", num(nb))
    for macro, k in (("WrongAction", "wrong action"), ("SilentLoss", "silent loss"), ("Loud", "loud")):
        put("TChain" + macro, pct(tot3[k], nb))
    put("TChainReplay", pct(prop.get("corrupted history is replayed to the model in turn 2", 0), sum(prop.values())))
    put("TChainRuns", num(sum(c.get("runs", 0) for c in cs))); put("TChainBackends", num(max((c.get("backends", 0) for c in cs), default=0)))

    # ---- version comparison and manual steps
    ver = load(CP + "/versions.json", {}) or {}
    for k, v in ver.get("macros", {}).items():
        put(k, v)
    man = load(os.path.join(HERE, "eval_manual.json"), {}) or {}
    for k, v in man.get("macros", {}).items():
        put(k, v)
    rec = man.get("recall", [])
    L = ["\\begin{tabular}{@{}p{0.50\\columnwidth}cp{0.36\\columnwidth}@{}}", "\\toprule", "Fix (abridged title) & Found & Reason if missed \\\\", "\\midrule"]
    for r in rec:
        L.append(f"{r['title']} & {'yes' if r['found'] else 'no'} & {r.get('why', '')} \\\\")
    L += ["\\bottomrule", "\\end{tabular}"]
    open(os.path.join(HERE, "tab_recall.tex"), "w").write("\n".join(L) + "\n")


study()
tool()
tex = open(os.path.join(HERE, "paper.tex")).read()
used = set(re.findall(r"\\([ST][A-Z][A-Za-z]+)", tex))
missing = sorted(u for u in used if u not in M and not (u.endswith("Raw") and u[:-3] in M))
with open(os.path.join(HERE, "numbers.tex"), "w") as f:
    f.write("% generated by gen_numbers.py -- do not edit\n")
    for k, v in sorted(M.items()):
        if not k.startswith("_"):
            f.write(f"\\newcommand{{\\{k}}}{{{v}\\xspace}}\n")
            if k.startswith("SRoot"):
                f.write(f"\\newcommand{{\\{k}Raw}}{{{v}}}\n")
    for k in missing:
        f.write(f"\\newcommand{{\\{k}}}{{\\textbf{{??}}\\xspace}}\n")
print("defined", len([k for k in M if not k.startswith("_")]), "macros; MISSING:", missing)
print("unused:", sorted(k for k in M if not k.startswith("_") and k not in used))
print("classes:", M.get("_classes_vllm"))
