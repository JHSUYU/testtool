"""Fourth system under test: Ollama's model parsers (Go, v0.40.17), driven through a probe test placed in
model/parsers (zz_probe_test.go): ParserForName(name).Init(tools, nil, nil); Add(chunk, done) per engine step.
Ollama always parses incrementally, so the relations are truth, chunk-invariance and truncation.

  python olp.py   -> /bulk/agent-serving/cp/ollama_bugs.json
"""
import collections
import json
import os
import subprocess
import sys

sys.path.insert(0, "/bulk/agent-serving/sut/harness")
import backends as B  # noqa: E402
import core  # noqa: E402
import fe  # noqa: E402
import sg  # noqa: E402

SUT = "/bulk/agent-serving/sut"
MAP = {"qwen3": "qwen3", "qwen3-coder": "qwen3coder", "deepseek3": "deepseekv31", "olmo3": "olmo3", "gemma4-no-thinking": "gemma4", "glm-4.7": "glm47",
       "lfm2": "lfm2", "laguna": "laguna", "poolside-v1": "laguna", "glimmer": "museglimmer", "ripple": "ripple", "nemotron-3-nano": "nemotron3",
       "harmony": "gptoss", "ministral": "magistral", "cogito": "qwen25"}
os.environ.setdefault("HF_HOME", B.HF)
os.environ.setdefault("HF_HUB_OFFLINE", "1")
MODES = fe.CHUNKINGS + [(f"sr{i}", fe.rand_chunks(i)) for i in (1, 2, 3)]


def go(cases):
    pin, pout = B.RUN + "/ollama_in.json", B.RUN + "/ollama_out.json"
    json.dump({"tools": fe.TOOLS, "cases": cases}, open(pin, "w"))
    env = dict(os.environ, GOPATH=SUT + "/gopath", GOCACHE=SUT + "/gocache", GOTOOLCHAIN="auto", GOFLAGS="-mod=mod", CGO_ENABLED="0", PROBE_IN=pin, PROBE_OUT=pout)
    r = subprocess.run([SUT + "/go/bin/go", "test", "./model/parsers", "-run", "TestProbe", "-count=1"], cwd=os.environ.get("OLLAMA_SRC", SUT + "/ollama-src"), env=env, capture_output=True, text=True)
    if "ok" not in r.stdout:
        raise SystemExit(r.stdout[-600:] + r.stderr[-600:])
    return {o["id"]: o for o in json.load(open(pout))}


def view(o):
    calls = [(c["name"], c["args"]) for c in o.get("calls") or []]
    return {"status": 500 if o.get("err") else 200, "exc": o.get("err"), "content": o.get("content") or "", "reasoning": o.get("thinking") or "",
            "calls": calls, "finish": "tool_calls" if calls else "stop", "proto": [], "ids": []}


if __name__ == "__main__":
    from transformers import AutoTokenizer
    cases, info = [], {}
    for name, bname in MAP.items():
        if not B.alive(bname):
            info[name] = None
            continue
        be = core.Backend(B.base(bname), B.model(bname))
        if not be.calibrate():
            info[name] = None
            continue
        S, meta = fe.build(be)
        try:
            tok = AutoTokenizer.from_pretrained(B.model(bname), trust_remote_code="--trust-remote-code" in B.ZOO[bname][4])
        except Exception:  # noqa
            tok = None
        eos, tcl = meta["eos"] or "", meta.get("think_close")
        texts = {}
        for k, st in S.items():
            if st["cls"] != "legit" or st["family"] in sg.SKIP_FAMILIES:
                continue
            w = be.wire(st["action"])
            if w is None:
                continue
            w = w.split(eos)[0] if eos and eos in w else w
            if tcl and tcl in w:
                w = w.split(tcl, 1)[1]
            w = w.lstrip("\n")
            if not w:
                continue
            ps = sg.pieces(tok, w)
            texts[k] = (w, ps)
            for m, c in MODES:
                cases.append({"id": f"{name}|{k}|{m}", "parser": name, "chunks": sg.group(ps, c)})
            if k in ("C", "N", "W"):
                for cut in range(1, len(ps)):
                    if "".join(ps[:cut]).rstrip() != w.rstrip():
                        cases.append({"id": f"{name}|{k}|X{cut}", "parser": name, "chunks": ps[:cut]})
        info[name] = (bname, S, meta, texts)
    print(len(cases), "cases", flush=True)
    res = go(cases)
    rows, status = [], {}
    for name, v in info.items():
        if v is None:
            status[name] = "format source unavailable"
            continue
        bname, S, meta, texts = v

        def chk(st, r):
            if r["status"] != 200:
                return ["parser-error:" + r["exc"][:40]]
            return [s for s in fe.check(st, r, [m for m in (meta["open"], meta["close"]) if m]) if not s.startswith("finish=")]
        gate = {k: chk(S[k], view(res[f"{name}|{k}|s1"])) for k in ("C", "PL") if k in texts}
        if any(gate.values()):
            status[name] = f"BASELINE FAILS {gate}"[:170]
            print(f"[{name:20s} <- {bname:11s}] {status[name]}", flush=True)
            continue
        status[name] = "ok"
        print(f"[{name:20s} <- {bname:11s}] ok", flush=True)
        for k, (w, ps) in texts.items():
            for m, _ in MODES:
                r = view(res[f"{name}|{k}|{m}"])
                sy = chk(S[k], r)
                if sy:
                    rows.append({"parser": name, "backend": bname, "step": k, "family": S[k]["family"], "mode": m, "symptoms": sy, "calls": r["calls"], "content": r["content"][:120], "text": w[:240]})
            if k in ("C", "N", "W"):
                truth = [(n, a) for n, a in S[k]["truth"]["calls"]]
                for cut in range(1, len(ps)):
                    o = res.get(f"{name}|{k}|X{cut}")
                    if not o:
                        continue
                    r = view(o)
                    bad = [(n, core.loads(a)) for n, a in r["calls"] if not isinstance(core.loads(a), tuple) and (n, core.loads(a)) not in truth]
                    if bad:
                        rows.append({"parser": name, "backend": bname, "step": k, "family": "truncated-call", "mode": "trunc", "symptoms": ["partial-call-returned-with-valid-json-args"],
                                     "calls": r["calls"], "content": "", "text": "".join(ps[:cut])[-90:], "cut": f"{cut}/{len(ps)}"})
                        break
    import mlxp
    RC = mlxp.__dict__.get("RC") or {"close-tag-in-arg": "tool delimiter inside an argument", "open-tag-in-arg": "tool delimiter inside an argument", "call-like-payload-in-arg": "tool delimiter inside an argument",
          "prose-mentions-open-tag": "tool delimiter in prose", "prose-mentions-close-tag": "tool delimiter in prose", "json-in-prose": "tool delimiter in prose",
          "truncated-call": "truncated call returned as a call", "typed-args": "argument type fidelity", "string-looks-typed": "argument type fidelity",
          "whitespace-in-arg": "argument whitespace fidelity", "unicode-escapes": "argument escaping", "code-payload": "argument escaping", "long-arg": "argument escaping",
          "zero-arg": "zero-argument call", "parallel-calls": "multiple calls", "duplicate-calls": "multiple calls", "text-plus-call": "text next to a call",
          "tool-name-charset": "tool name characters", "single-call": "single call (chunking)", "plain-answer": "plain answer"}
    # Ollama parser names that share one Go type count once
    ALIAS = {"poolside-v1": "laguna"}
    chunk_broken = {ALIAS.get(r["parser"], r["parser"]) for r in rows if r["family"] == "single-call"}
    s1fam = {(ALIAS.get(r["parser"], r["parser"]), r["family"]) for r in rows if r["mode"] in ("s1", "trunc")}
    cons = collections.defaultdict(lambda: {"families": set(), "symptoms": collections.Counter(), "ex": None, "modes": set()})
    # A truncation finding needs a step whose complete output is handled correctly; otherwise the difference from the
    # truth comes from another defect (type or whitespace fidelity), not from the cut.
    bad_steps = {(r["parser"], r["step"]) for r in rows if r["family"] != "truncated-call"}
    rows = [r for r in rows if not (r["family"] == "truncated-call" and (r["parser"], r["step"]) in bad_steps)]
    for r in rows:
        p = ALIAS.get(r["parser"], r["parser"])
        rc = RC.get(r["family"], r["family"])
        if rc == "argument escaping" and set(r["symptoms"]) <= {"arg-whitespace-changed"}:
            rc = "argument whitespace fidelity"        # the payload only lost leading/trailing whitespace: same root cause
        if p in chunk_broken and (p, r["family"]) not in s1fam:
            rc = "single call (chunking)"
        c = cons[(p, rc)]
        c["families"].add(r["family"]); c["symptoms"].update(r["symptoms"]); c["modes"].add(r["mode"]); c["ex"] = c["ex"] or r
    out = [{"parser": k[0], "root_cause": k[1], "families": sorted(v["families"]), "symptoms": dict(v["symptoms"]), "modes": sorted(v["modes"]), "example": v["ex"]} for k, v in sorted(cons.items())]
    json.dump({"status": status, "bugs": out}, open(B.RUN + f"/ollama_bugs{os.environ.get('TAG', '')}.json", "w"), indent=1, ensure_ascii=False)
    print(f"\nOllama: {sum(1 for v in status.values() if v == 'ok')} parsers with a clean baseline; candidates (parser x root cause): {len(out)}")
    for o in out:
        ex = o["example"]
        print(f"  {o['parser']:18s} | {o['root_cause'][:36]:36s} {list(o['symptoms'])[:3]} | {ex['step']} {ex['mode']} calls={str(ex['calls'])[:80]} content={ex['content'][:40]!r} {ex.get('cut', '')}")
