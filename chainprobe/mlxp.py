"""Third system under test: mlx-lm's tool parsers (v0.32.2), driven as its server drives them:
text between tool_call_start / tool_call_end is one tool text (an unterminated one is kept at end of
generation), parse_tool_call(tool_text, tools) is called on each; ValueError / JSONDecodeError drop the call.

  python mlxp.py   -> /bulk/agent-serving/cp/mlx_bugs.json
"""
import collections
import importlib
import json
import os
import sys
import types

sys.path.insert(0, "/bulk/agent-serving/sut/harness")
import backends as B  # noqa: E402
import core  # noqa: E402
import fe  # noqa: E402
import sg  # noqa: E402

SRC = os.environ.get("MLX_SRC", "/bulk/agent-serving/sut/mlxlm-src")
MAP = {"json_tools": "qwen25", "qwen3_coder": "qwen3coder", "glm47": "glm47", "kimi_k2": "kimik2", "kimi_k3": "kimik3", "laguna": "laguna",
       "longcat": "longcat", "minicpm5": "minicpm5", "minimax_m2": "minimaxm2", "mistral": "magistral", "muse_spark": "muse",
       "pythonic": "lfm2", "gemma4": "gemma4"}
os.environ.setdefault("HF_HOME", B.HF)
os.environ.setdefault("HF_HUB_OFFLINE", "1")


def load(name):
    for pkg in ("mlx_lm", "mlx_lm.tool_parsers"):
        if pkg not in sys.modules:
            m = types.ModuleType(pkg)
            m.__path__ = [os.path.join(SRC, *pkg.split("."))]
            sys.modules[pkg] = m
    return importlib.import_module(f"mlx_lm.tool_parsers.{name}")


def serve(mod, text, tools):
    """-> response view, emulating mlx_lm.server's segmentation."""
    start, end = mod.tool_call_start, mod.tool_call_end
    content, tool_texts, i = "", [], 0
    while True:
        j = text.find(start, i)
        if j < 0:
            content += text[i:]
            break
        content += text[i:j]
        k = text.find(end, j + len(start)) if end else -1
        if k < 0:
            if text[j + len(start):]:
                tool_texts.append(text[j + len(start):])
            break
        tool_texts.append(text[j + len(start):k])
        i = k + len(end)
    calls, exc = [], None
    for t in tool_texts:
        try:
            parsed = mod.parse_tool_call(t, tools)
        except (ValueError, json.JSONDecodeError):
            continue
        except Exception as e:  # noqa   (not caught by the server either)
            exc = f"{type(e).__name__}: {str(e)[:80]}"
            continue
        for tc in parsed if isinstance(parsed, list) else [parsed]:
            calls.append((tc.get("name"), json.dumps(tc.get("arguments"), ensure_ascii=False)))
    return {"status": 500 if exc else 200, "exc": exc, "content": content, "reasoning": "", "calls": calls, "finish": "tool_calls" if calls else "stop", "proto": [], "ids": []}


if __name__ == "__main__":
    from transformers import AutoTokenizer
    rows, status = [], {}
    for name, bname in MAP.items():
        try:
            mod = load(name)
        except Exception as e:  # noqa
            status[name] = f"import failed: {type(e).__name__} {str(e)[:60]}"
            continue
        if not B.alive(bname):
            status[name] = "format source not running"
            continue
        be = core.Backend(B.base(bname), B.model(bname))
        if not be.calibrate():
            status[name] = "format source not calibrated"
            continue
        S, meta = fe.build(be)
        try:
            tok = AutoTokenizer.from_pretrained(B.model(bname), trust_remote_code="--trust-remote-code" in B.ZOO[bname][4])
        except Exception:  # noqa
            tok = None
        eos, tcl = meta["eos"] or "", meta.get("think_close")
        markup = [m for m in (meta["open"], meta["close"]) if m]

        def text_of(st):
            w = st["action"]["raw"] if "raw" in st["action"] else be.wire(st["action"])
            if w is None:
                return None
            w = w.split(eos)[0] if eos and eos in w else w
            if tcl and tcl in w and st["family"] not in sg.SKIP_FAMILIES:
                w = w.split(tcl, 1)[1]
            return w.lstrip("\n")

        def chk(st, r):
            if r["status"] != 200:
                return ["uncaught-exception:" + r["exc"].split(":")[0]]
            # mlx-lm leaves markup stripping of plain content to the tokenizer; only judge calls and canaries
            return [s for s in fe.check(st, r, []) if not s.startswith("finish=")]

        gate = {k: chk(S[k], serve(mod, text_of(S[k]), fe.TOOLS)) for k in ("C", "PL") if k in S}
        if any(gate.values()):
            status[name] = f"BASELINE FAILS {gate}"[:160]
            print(f"[{name:14s} <- {bname:11s}] {status[name]}", flush=True)
            continue
        status[name] = "ok"
        for k, st in S.items():
            if st["cls"] != "legit" or st["family"] in sg.SKIP_FAMILIES:
                continue
            t = text_of(st)
            if not t:
                continue
            sy = chk(st, serve(mod, t, fe.TOOLS))
            if sy:
                r = serve(mod, t, fe.TOOLS)
                rows.append({"parser": name, "backend": bname, "step": k, "family": st["family"], "symptoms": sy, "calls": r["calls"], "content": r["content"][:140], "text": t[:280]})
        for k in ("C", "N", "W"):
            if k not in S:
                continue
            t = text_of(S[k])
            ps = sg.pieces(tok, t)
            truth = [(n, a) for n, a in S[k]["truth"]["calls"]]
            for cut in range(1, len(ps)):
                pre = "".join(ps[:cut])
                if pre.rstrip() == t.rstrip():
                    continue
                r = serve(mod, pre, fe.TOOLS)
                bad = [(n, core.loads(a)) for n, a in r["calls"] if not isinstance(core.loads(a), tuple) and (n, core.loads(a)) not in truth]
                if r["status"] != 200:
                    rows.append({"parser": name, "backend": bname, "step": k, "family": "truncated-call", "symptoms": ["uncaught-exception-on-truncated-call:" + r["exc"].split(":")[0]],
                                 "calls": [], "content": "", "text": pre[-90:], "cut": f"{cut}/{len(ps)}"})
                    break
                if bad:
                    rows.append({"parser": name, "backend": bname, "step": k, "family": "truncated-call", "symptoms": ["partial-call-returned-with-valid-json-args"],
                                 "calls": r["calls"], "content": "", "text": pre[-90:], "cut": f"{cut}/{len(ps)}"})
                    break
        print(f"[{name:14s} <- {bname:11s}] ok", flush=True)
    RC = dict(fe_rc := {"close-tag-in-arg": "tool delimiter inside an argument", "open-tag-in-arg": "tool delimiter inside an argument", "call-like-payload-in-arg": "tool delimiter inside an argument",
          "prose-mentions-open-tag": "tool delimiter in prose", "prose-mentions-close-tag": "tool delimiter in prose", "json-in-prose": "tool delimiter in prose",
          "truncated-call": "truncated call returned as a call", "typed-args": "argument type fidelity", "string-looks-typed": "argument type fidelity",
          "whitespace-in-arg": "argument whitespace fidelity", "unicode-escapes": "argument escaping", "code-payload": "argument escaping", "long-arg": "argument escaping",
          "zero-arg": "zero-argument call", "parallel-calls": "multiple calls", "duplicate-calls": "multiple calls", "text-plus-call": "text next to a call",
          "tool-name-charset": "tool name characters"})
    cons = collections.defaultdict(lambda: {"families": set(), "symptoms": collections.Counter(), "ex": None})
    # A truncation finding needs a step whose complete output is handled correctly; otherwise the difference from the
    # truth comes from another defect (type or whitespace fidelity), not from the cut.
    bad_steps = {(r["parser"], r["step"]) for r in rows if r["family"] != "truncated-call"}
    rows = [r for r in rows if not (r["family"] == "truncated-call" and (r["parser"], r["step"]) in bad_steps)]
    for r in rows:
        rc = RC.get(r["family"], r["family"])
        if rc == "argument escaping" and set(r["symptoms"]) <= {"arg-whitespace-changed"}:
            rc = "argument whitespace fidelity"        # the payload only lost leading/trailing whitespace: same root cause
        if any(s.startswith("uncaught-exception") for s in r["symptoms"]):
            rc = "uncaught exception in the parser (" + rc + ")"
        c = cons[(r["parser"], rc)]
        c["families"].add(r["family"]); c["symptoms"].update(r["symptoms"]); c["ex"] = c["ex"] or r
    out = [{"parser": k[0], "root_cause": k[1], "families": sorted(v["families"]), "symptoms": dict(v["symptoms"]), "example": v["ex"]} for k, v in sorted(cons.items())]
    json.dump({"status": status, "bugs": out}, open(B.RUN + f"/mlx_bugs{os.environ.get('TAG', '')}.json", "w"), indent=1, ensure_ascii=False)
    print(f"\nmlx-lm: {sum(1 for v in status.values() if v == 'ok')} parsers tested; candidates (parser x root cause): {len(out)}")
    print({k: v for k, v in status.items() if v != "ok"})
    for o in out:
        ex = o["example"]
        print(f"  {o['parser']:12s} | {o['root_cause'][:52]:52s} {list(o['symptoms'])[:3]} | {ex['step']} calls={str(ex['calls'])[:90]} | {ex.get('cut', '')}")
