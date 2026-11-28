"""Deduplicate frontend findings into candidate bugs.

A candidate bug = (parser module at fault, defect family, code path), code path in {non-stream, stream}.
Aliases of one parser module (glm45/glm47, qwen3_coder/qwen3_xml ...) count once.  Several steps of one
family (N, N2, N3) count once.  Deviant model formats are listed separately and are NOT counted.

  python fe_report.py [-v] [--md]      reads /bulk/agent-serving/cp/fe/*.jsonl, writes fe_bugs.json
"""
import collections
import glob
import json
import os
import re
import sys

import backends as B

V = "-v" in sys.argv
SITE = "/bulk/agent-serving/venv/lib/python3.12/site-packages/vllm/"


def modules():
    out = {}
    for kind, f in (("tool", "tool_parsers/__init__.py"), ("reasoning", "reasoning/__init__.py")):
        s = open(SITE + f).read()
        for name, mod in re.findall(r'"([\w\.\-]+)":\s*\(\s*(?:#.*\n\s*)?"([\w\.]+)"', s):
            out[(kind, name)] = mod.split(".")[-1]
    return out


MOD = modules()
REASONING_FAMILIES = {"reasoning+answer", "reasoning+call", "reasoning+text+call", "reasoning+parallel", "reasoning-mentions-call",
                      "prose-mentions-think-tag", "reasoning-mentions-think-tag", "think-tag-in-arg",
                      "truncated-inside-reasoning", "reasoning-only", "json-in-reasoning"}
STREAM = {"s1", "s2", "s3", "s5", "s8", "sall", "sr1", "sr2", "sr3"}


def load():
    cells = collections.defaultdict(dict)       # (backend, kind, step, knob) -> mode -> record
    meta = {}
    for fn in sorted(glob.glob(B.RUN + "/fe" + os.environ.get("TAG", "") + "/*.jsonl")):
        rows = [json.loads(l) for l in open(fn)]
        if not rows or not rows[0]["meta"].get("calibrated"):
            continue
        b = rows[0]["backend"]
        meta[b] = rows[0]
        for r in rows[1:]:
            key = (b, r["kind"], r["step"], r.get("knob") or "")
            if r["kind"] == "X":
                cells[key].setdefault(r["mode"], []).append(r)
            else:
                cells[key][r["mode"]] = r
    return cells, meta


def component(meta, family, symptoms):
    tp, rp = meta["meta"].get("tool_parser"), meta["meta"].get("reasoning_parser")
    tm, rm = MOD.get(("tool", tp), tp), MOD.get(("reasoning", rp), rp)
    reasoningish = family in REASONING_FAMILIES or any("reasoning" in s for s in symptoms)
    if reasoningish and rp:
        return f"reasoning:{rm}" if family in ("reasoning+answer", "prose-mentions-think-tag", "reasoning-mentions-think-tag", "truncated-inside-reasoning", "reasoning-only") else f"reasoning:{rm} x tool:{tm}"
    return f"tool:{tm}"


def main():
    cells, meta = load()
    bugs = collections.defaultdict(lambda: {"backends": set(), "symptoms": collections.Counter(), "steps": set(), "examples": [], "modes": set()})
    deviant = collections.defaultdict(set)
    matrix = collections.defaultdict(dict)
    def clean(b, step, mode):
        r = cells.get((b, "T", step, ""), {}).get(mode)
        return r is None or not [x for x in r["symptoms"] if not x.startswith("info:")]

    gate = {}        # (backend, path) -> reason it is quarantined
    for b in meta:
        for path, mode in (("non-stream", "ns"), ("stream", "s1")):
            bad = [st for st in ("C", "PL") if not clean(b, st, mode)]
            if bad:
                gate[(b, path)] = f"baseline {'/'.join(bad)} fails in {mode}"
    quarantined = collections.defaultdict(set)
    special_only = collections.defaultdict(set)      # (component, family) -> backends: only when the marker is the control token
    unverified = collections.defaultdict(set)        # plain-token spelling could not be produced
    XFAM = {"partial-call-returned-with-valid-json-args": "truncated-call"}
    work = []
    for (b, kind, step, knob), modes in sorted(cells.items()):
        if kind == "TP":
            continue
        if kind == "X":
            # split by symptom: a completed-looking call, an error, or a finish_reason that hides the truncation.
            # (a call with unparseable arguments plus finish_reason=length is what the API specifies: not counted)
            for xf in ("truncated-call", "truncated-error", "truncated-finish"):
                sub = {}
                for m, recs in modes.items():
                    keep = []
                    for rr in recs:
                        sy = [x for x in rr["symptoms"] if (XFAM.get(x) == xf) or (xf == "truncated-error" and x.startswith("http-"))
                              or (xf == "truncated-finish" and x.startswith("finish=") and x.endswith("-on-truncated-output"))]
                        if sy:
                            keep.append(dict(rr, symptoms=sy))
                    if keep:
                        sub[m] = keep
                if sub and xf == "truncated-call" and not (clean(b, step, "ns") and clean(b, step, "s1")):
                    continue        # the complete output of this step is already mishandled: not a truncation finding
                if sub:
                    work.append((b, kind, step, knob, sub, xf))
        else:
            work.append((b, kind, step, knob, modes, None))
    for (b, kind, step, knob, modes, xf) in work:
        if kind == "X":
            fam = xf
            cls = "fault"
        elif kind == "SC":
            # with the plain spelling a wrong value is a type-fidelity defect; a value that is right there and wrong
            # under an equivalent spelling of the same type is the schema-spelling class
            fam = "typed-args" if knob == "plain" else "schema-spelling"
            cls = "legit"
        elif kind == "O":
            fam = ("knob:" + knob.split("/")[0]) if not knob.startswith("tool_choice") else "tool_choice:" + knob.split("=")[1]
            cls = "legit"
        else:
            info = meta[b]["steps"][step]
            fam, cls = info["family"], info["cls"]
        per_path = {"non-stream": collections.Counter(), "stream": collections.Counter()}
        sym_modes = collections.defaultdict(set)
        for mode, r in modes.items():
            recs = r if isinstance(r, list) else [r]
            for rr in recs:
                for s in rr["symptoms"]:
                    per_path["non-stream" if mode == "ns" else "stream"][s] += 1
                    sym_modes[s].add(mode)
        tp = cells.get((b, "TP", step, "")) if kind == "T" else None
        if tp is not None and any(sy_ for sy_ in per_path.values()):
            comp0 = component(meta[b], fam, set().union(*per_path.values()))
            if any(r.get("unavailable") or r.get("plain_ok") is False for r in tp.values()):
                unverified[(comp0, fam)].add(b)
                continue
            pp = {"non-stream": collections.Counter(), "stream": collections.Counter()}
            for m_, r_ in tp.items():
                for s_ in r_["symptoms"]:
                    pp["non-stream" if m_ == "ns" else "stream"][s_] += 1
            for path_ in per_path:
                if per_path[path_] and not [x for x in pp[path_] if not x.startswith("info:")]:
                    special_only[(comp0, fam)].add(b)
            per_path = pp
        for path, sy in per_path.items():
            if not sy:
                continue
            sy = collections.Counter({k_: v_ for k_, v_ in sy.items() if not k_.startswith("info:")})
            if not sy:
                continue
            if kind == "SC" and knob != "plain":
                basecell = cells.get((b, "SC", step, "plain"), {})
                if any(rr_["symptoms"] for m_, rr_ in basecell.items() if (m_ == "ns") == (path == "non-stream")):
                    continue
            if kind == "O":
                # count a knob finding only if the same step is clean without the knob
                basecell = cells.get((b, "T", step, ""), {})
                if any(rr_["symptoms"] for m_, rr_ in basecell.items() if (m_ == "ns") == (path == "non-stream")):
                    continue
            mode0 = "ns" if path == "non-stream" else "s1"
            why = gate.get((b, path))
            if not why and fam in ("parallel-calls", "duplicate-calls", "reasoning+parallel") and step != "D" and not clean(b, "P", "ns"):
                why = "parallel format unverified (P fails non-stream)"
            if not why and fam in REASONING_FAMILIES and fam != "think-tag-in-arg" and "RO" in meta[b]["steps"] and not clean(b, "RO", mode0):
                why = f"reasoning format unverified (RO fails in {mode0})"
            if not why and fam in REASONING_FAMILIES and not meta[b]["meta"].get("reasoning_parser"):
                why = "no reasoning parser configured for this backend"
            if why:
                quarantined[(b, path, why)].add(fam)
                continue
            if cls == "deviant":
                deviant[(fam, path, tuple(sorted(sy)))].add(b)
                continue
            comp = component(meta[b], fam, sy)
            k = (comp, fam, path)
            e = bugs[k]
            e["backends"].add(b)
            e["steps"].add(step + ("" if not knob else f"[{knob}]"))
            for s in sy:
                e["symptoms"][s] += 1
            if kind != "X" and path == "stream":
                # chunk-dependent: the symptom shows under some chunkings only
                for s, ms in sym_modes.items():
                    sm = ms & STREAM
                    if sm and sm != STREAM & set(modes):
                        e["modes"].add(f"{s} only with chunking {sorted(sm)}")
            if len(e["examples"]) < 2:
                rr = next(iter(modes.values()))
                rr = next((x for m, x in modes.items() if (m == "ns") == (path == "non-stream") and not isinstance(x, list) and x["symptoms"]), None) \
                    or next((x[0] for m, x in modes.items() if isinstance(x, list) and (m == "ns") == (path == "non-stream")), rr)
                if isinstance(rr, list):
                    rr = rr[0]
                e["examples"].append({"backend": b, "step": step, "knob": knob, "mode": rr.get("mode"), "cut": rr.get("cut"), "calls": rr.get("calls"),
                                      "content": rr.get("content"), "reasoning": rr.get("reasoning"), "finish": rr.get("finish"), "tail": rr.get("tail")})
            cur = matrix[fam].get(b, "")
            matrix[fam][b] = "".join(sorted(set(cur + ("N" if path == "non-stream" else "S"))))
    # ---- conservative count: one per (component, root-cause class), stream and non-stream merged
    RC = {"close-tag-in-arg": "tool delimiter inside an argument", "open-tag-in-arg": "tool delimiter inside an argument",
          "call-like-payload-in-arg": "tool delimiter inside an argument",
          "prose-mentions-open-tag": "tool delimiter in prose", "prose-mentions-close-tag": "tool delimiter in prose", "json-in-prose": "tool delimiter in prose",
          "think-tag-in-arg": "think delimiter after reasoning ended", "prose-mentions-think-tag": "think delimiter after reasoning ended",
          "reasoning-mentions-think-tag": "think open tag inside reasoning",
          "truncated-call": "truncated call returned as a call", "truncated-error": "error on truncated output",
          "truncated-finish": "finish_reason hides truncation", "schema-spelling": "argument value depends on schema spelling",
          "typed-args": "argument type fidelity", "string-looks-typed": "argument type fidelity",
          "whitespace-in-arg": "argument whitespace fidelity",
          "unicode-escapes": "argument escaping", "code-payload": "argument escaping", "long-arg": "argument escaping",
          "zero-arg": "zero-argument call", "single-call": "single call (chunking)", "plain-answer": "plain answer",
          "parallel-calls": "multiple calls", "duplicate-calls": "multiple calls", "reasoning+parallel": "multiple calls",
          "text-plus-call": "text next to a call", "reasoning+text+call": "reasoning/text/call composition",
          "reasoning+call": "reasoning/text/call composition", "reasoning+answer": "reasoning/text/call composition",
          "tool-name-charset": "tool name characters", "reasoning-mentions-call": "AMBIGUOUS: call markup inside reasoning",
          "truncated-inside-reasoning": "reasoning cut by max_tokens", "reasoning-only": "reasoning-only output", "json-in-reasoning": "JSON text inside reasoning"}
    cons = collections.defaultdict(lambda: {"families": set(), "paths": set(), "backends": set()})
    # a parser whose plain single call already breaks under some token batching: every stream-only finding of
    # that parser is attributed to that one root cause
    chunk_broken = {comp for (comp, fam, path) in bugs if fam == "single-call"}
    for (comp, fam, path), e in bugs.items():
        rc = RC.get(fam, fam.split("=")[0] if fam.startswith("knob:") else fam)
        if comp in chunk_broken and path == "stream" and (comp, fam, "non-stream") not in bugs:
            rc = "single call (chunking)"
        if rc == "argument escaping" and set(e["symptoms"]) <= {"arg-whitespace-changed"}:
            rc = "argument whitespace fidelity"        # the payload only lost leading/trailing whitespace: same root cause
        if fam == "truncated-finish":
            # finish_reason is computed in code shared by all parsers: one candidate, not one per parser
            comp = "shared:finish_reason on truncated output"
        if fam == "schema-spelling":
            # the coercion code is shared by many parsers: one candidate per distinct symptom signature, not per parser
            sig = sorted({x.split(":")[0] if x.startswith("arg-type-changed") else x for x in e["symptoms"]})
            if set(e["symptoms"]) == {"arg-type-changed:str->NoneType"}:
                rc = "AMBIGUOUS: the string \"null\" under a nullable schema"
            comp = "shared:schema-driven argument coercion [" + ", ".join(sig) + "]"
        c = cons[(comp, rc)]
        c["families"].add(fam); c["paths"].add(path); c["backends"] |= e["backends"]
    amb = {k for k in cons if k[1].startswith("AMBIGUOUS")}
    names = sorted(meta)
    print(f"{'defect family':30s}" + "".join(f"{n[:7]:>8s}" for n in names))
    for fam in sorted(matrix):
        print(f"{fam[:30]:30s}" + "".join(f"{matrix[fam].get(n, '.'):>8s}" for n in names))
    print("N = non-stream path, S = stream path\n")
    out = []
    for (comp, fam, path), e in sorted(bugs.items()):
        out.append({"component": comp, "family": fam, "path": path, "backends": sorted(e["backends"]), "steps": sorted(e["steps"]),
                    "symptoms": dict(e["symptoms"]), "chunk_dependent": sorted(e["modes"]), "examples": e["examples"]})
    json.dump(out, open(B.RUN + f"/fe_bugs{os.environ.get('TAG', '')}.json", "w"), indent=1, ensure_ascii=False)
    by_comp = collections.Counter(o["component"] for o in out)
    merged = {(o["component"], o["family"]) for o in out}
    print(f"candidate bugs (component x family x path): {len(out)}   merged over path: {len(merged)}   components: {len(by_comp)}   backends: {len(names)}")
    for c, n in by_comp.most_common():
        print(f"  {n:3d}  {c}")
    fams = collections.Counter(o["family"] for o in out)
    print("by family:", dict(fams.most_common()))
    print(f"chunk-dependent: {sum(1 for o in out if o['chunk_dependent'])}")
    print(f"\nCONSERVATIVE (component x root-cause class, paths merged, ambiguous excluded): {len(cons) - len(amb)}   (+{len(amb)} ambiguous)")
    for rc, n in collections.Counter(k[1] for k in cons).most_common():
        print(f"  {n:3d}  {rc}")
    json.dump([{"component": k[0], "root_cause": k[1], "families": sorted(v["families"]), "paths": sorted(v["paths"]), "backends": sorted(v["backends"])}
               for k, v in sorted(cons.items())], open(B.RUN + f"/fe_bugs_conservative{os.environ.get('TAG', '')}.json", "w"), indent=1)
    counted = {(k[0], f) for k, v in cons.items() for f in v["families"]}
    so = {k: sorted(v) for k, v in special_only.items() if k not in counted}
    json.dump({"special_token_only": [{"component": k[0], "family": k[1], "backends": v} for k, v in sorted(so.items())],
               "unverified": [{"component": k[0], "family": k[1], "backends": sorted(v)} for k, v in sorted(unverified.items())]},
              open(B.RUN + f"/fe_special_only{os.environ.get('TAG', '')}.json", "w"), indent=1)
    print(f"\nNOT counted: {len(so)} (component x family) show only when the quoted marker is the control token itself; "
          f"{len(unverified)} could not be spelled with ordinary tokens")
    print(f"\nquarantined, NOT counted ({len(quarantined)} backend-paths; harness/format mismatch or a path that is broken outright):")
    for (b, path, why), fams in sorted(quarantined.items()):
        print(f"  {b:12s} {path:10s} {why}  [{len(fams)} families]")
    if deviant:
        print("\nnot counted (deviant model formats):")
        for (fam, path, sy), bs in sorted(deviant.items()):
            print(f"  {fam} / {path}: {list(sy)}  on {sorted(bs)}")
    if V:
        for o in out:
            print(f"\n[{o['component']}] {o['family']} / {o['path']}  steps={o['steps'][:6]} backends={o['backends']}")
            print("   symptoms:", o["symptoms"], "| chunk:", o["chunk_dependent"][:2])
            ex = o["examples"][0]
            print("   e.g.", json.dumps(ex, ensure_ascii=False)[:330])


if __name__ == "__main__":
    main()
