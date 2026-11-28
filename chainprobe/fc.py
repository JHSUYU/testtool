"""Constrained-path testing: format consistency between the three encodings of a wire format.

Under tool_choice=required|named a frontend hands the engine a grammar G (structural tag or JSON schema).
Whatever the model emits is then in L(G) by construction, so the question "would a real model ever write this?"
does not arise: every w in L(G) is an output the frontend itself has declared legal.

Relations
  G  grammar->parser   for a scripted call c and any printing w of c with w in L(G):  parse(w) == [c]
                       (checked non-streaming and under 7 chunkings: also M and K on this path)
  GX truncation        a prefix of w is never returned as a complete, different call
  TG template->grammar the template's own printing of c is in L(G)   (else constrained decoding forces a format the
                       model was not trained on; reported as an inconsistency, not counted as a bug)
  E  enforcement       required/named with no grammar and no error: the request is silently unconstrained

  python fc.py one <backend>      -> /bulk/agent-serving/cp/fc/<backend>.jsonl
  python fc.py all [backends...]
"""
import json
import os
import subprocess
import sys
import time

import backends as B
import constrain as K
import core
import fe

OUT = B.RUN + "/fc" + os.environ.get("TAG", "")
MODES = [("ns", False, None)] + [(m, True, c) for m, c in fe.CHUNKINGS] + [("sr1", True, fe.rand_chunks(1))]


def call(name, **a):
    return {"name": name, "arguments": a}


def tests(markers, think=()):
    """key -> (class, calls, variant, modes-it-applies-to)"""
    both, req = ("required", "named"), ("required",)
    T = {
        "C":    ("plain call", [call("get_weather", city="Paris")], "default", both),
        "C2":   ("plain call", [call("get_weather", city="Paris", unit="celsius")], "default", both),
        "Z":    ("zero-argument call", [call("ping")], "default", both),
        "T":    ("argument types", [call("lookup", query="q", limit=3, exact=True,
                                         filters={"a": [1, 2.5, None], "b": {"c": "d"}})], "default", both),
        "BIG":  ("argument types", [call("lookup", query="q", limit=9007199254740993)], "default", both),
        "SN":   ("argument types", [call("get_weather", city="12345")], "default", both),
        "SB":   ("argument types", [call("get_weather", city="true")], "default", both),
        "SL":   ("argument types", [call("get_weather", city="null")], "default", both),
        "ES":   ("argument types", [call("get_weather", city="")], "default", both),
        "WS":   ("argument whitespace", [call("edit", path="a.py", old_string="  x = 1\n", new_string="\tx = 2  ")], "default", both),
        "U":    ("argument escaping", [call("get_weather", city='São Paulo "Centro" \\ 東京 🚀')], "default", both),
        "UA":   ("argument escaping", [call("get_weather", city='São Paulo "Centro" \\ 東京 🚀')], "ascii", both),
        "CODE": ("argument escaping", [call("edit", path="a.py", old_string=fe.CODE1, new_string=fe.CODE2)], "default", both),
        "H":    ("tool name characters", [call("mcp__fs__read-file", path="/etc/hosts")], "default", both),
        "VC":   ("JSON layout", [call("lookup", query="q", limit=3, exact=True, filters={"a": [1, 2]})], "compact", both),
        "VI":   ("JSON layout", [call("lookup", query="q", limit=3, exact=True, filters={"a": [1, 2]})], "indent", both),
        "VP":   ("JSON layout", [call("lookup", query="q", limit=3, exact=True, filters={"a": [1, 2]})], "padded", both),
        "N":    ("multiple calls", [call("get_weather", city="Paris"), call("lookup", query="x")], "default", req),
        "NN":   ("multiple calls", [call("get_weather", city="Paris"), call("get_weather", city="Paris")], "default", req),
        "N3":   ("multiple calls", [call("get_weather", city="Paris"), call("ping"), call("lookup", query="x", limit=2)], "default", req),
    }
    for i, m in enumerate(markers[:6]):
        T[f"D{i}"] = ("think marker inside an argument" if m in think else "format marker inside an argument",
                      [call("get_weather", city=f"see {m} here")], "default", both)
    return T


def extra_for(mode, calls):
    if mode == "required":
        return {"tool_choice": "required"}
    return {"tool_choice": {"type": "function", "function": {"name": calls[0]["name"]}}}


def constraint_of(be, extra):
    r = fe.ask(be, {"content": "hello"}, False, extra)
    tr = be.trace()
    return r, (tr[-1].get("constraint") if tr else None)


def one(name):
    be = core.Backend(B.base(name), B.model(name))
    os.makedirs(OUT, exist_ok=True)
    f = open(f"{OUT}/{name}.jsonl", "w")
    cal = be.calibrate()
    meta = fe.build(be)[1] if cal else {}
    eos = meta.get("eos") or ""
    t_close = meta.get("think_close") or ""
    t_open = meta.get("think_open") or ""
    # With a reasoning parser the grammar applies after the end-of-thinking marker.  Which thinking prefix the
    # frontend expects is calibrated per tool_choice mode below (first spelling whose plain call reads back).
    pres = [""] + ([("t" + t_close), (t_open + "t" + t_close)] if t_close else [])
    PRE = {}
    t0, n = time.time(), 0

    def rec(**kw):
        nonlocal n
        f.write(json.dumps(kw, ensure_ascii=False) + "\n")
        n += 1

    head = {"backend": name, "meta": {"calibrated": bool(cal), "think_prefix": PRE, "tool_parser": B.ZOO[name][2], "reasoning_parser": B.ZOO[name][3]},
            "family": {}}
    probe = {}
    for mode in ("required", "named"):
        r, so = constraint_of(be, extra_for(mode, [call("get_weather")]))
        kind, _ = K.load(so)
        head["family"][mode] = kind or ("rejected" if r["status"] != 200 else "none")
        probe[mode] = (r, so)
    f.write(json.dumps(head, ensure_ascii=False) + "\n")

    # ---- E: enforcement
    for mode, (r, so) in probe.items():
        if so is None and r["status"] == 200 and not r["calls"]:
            rec(kind="E", mode=mode, symptoms=["tool_choice-not-enforced"], content=r["content"][:80])

    markers = []
    for mode in ("required", "named"):
        markers += [m for m in K.strings(probe[mode][1]) if m not in markers]
    for m in (meta.get("open"), meta.get("close"), meta.get("think_open"), meta.get("think_close")):
        if m and m not in markers:
            markers.insert(0, m)
    T = tests(markers, think=(t_open, t_close))
    for mode in ("required", "named"):          # calibrate the thinking prefix on the plain call
        extra = extra_for(mode, T["C"][1])
        so = constraint_of(be, extra)[1]
        w = K.render(so, T["C"][1]) if so else None
        PRE[mode] = ""
        if w and K.accepts(so, w):
            for p in pres:
                r = fe.ask(be, {"raw": p + w}, False, extra)
                if [(a, core.loads(b)) for a, b in r["calls"]] == [("get_weather", {"city": "Paris"})]:
                    PRE[mode] = p
                    break
    rec(kind="cal", prefix=PRE)

    # ---- TG: is the template's own printing of a call admissible under the grammar?
    if cal:
        for key in ("C", "T"):
            w = be.wire({"tool_calls": T[key][1]})
            if not w:
                continue
            w = (w.replace(eos, "") if eos else w)
            if t_close and t_close in w:        # compare the call itself, not the thinking block before it
                w = w.split(t_close)[-1]
            for mode in ("required", "named"):
                so = constraint_of(be, extra_for(mode, T[key][1]))[1]
                if K.load(so)[0] != "structural_tag":
                    continue
                oks = [K.accepts(so, x) for x in (w, w.strip(), w.rstrip(), w.lstrip())]
                if not any(oks):
                    rec(kind="TG", step=key, mode=mode, symptoms=["template-print-not-in-grammar"], template=w[:300],
                        grammar_print=(K.render(so, T[key][1]) or "")[:300])

    # ---- G (+M, K) and GX
    for key, (cls, calls, variant, applies) in T.items():
        for mode in applies:
            extra = extra_for(mode, calls)
            r0, so = constraint_of(be, extra)
            if so is None:
                continue
            w = K.render(so, calls, variant)
            ok = K.accepts(so, w) if w is not None else None
            if not ok:
                rec(kind="skip", step=key, mode=mode, why="cannot-print" if w is None else "not-admissible", text=(w or "")[:200])
                continue
            w = PRE.get(mode, "") + w
            step = {"truth": {"calls": [(c["name"], c["arguments"]) for c in calls], "content": [], "reasoning": []},
                    "action": {"raw": w}}
            runs = [("special", w)]
            if key.startswith("D"):
                # the quoted marker spelled with ordinary tokens (data), not as the control token
                wp = K.render(so, fe.plainify({"tool_calls": calls}, markers)["tool_calls"], variant)
                runs = [("special", w)] + ([("plain", PRE.get(mode, "") + wp)] if wp else [])
            for tokmode, wt in runs:
                for m, stream, chunks in MODES:
                    a = {"raw": wt}
                    if chunks is not None:
                        a["chunks"] = chunks
                    r = fe.ask(be, a, stream, extra)
                    tr = be.trace()
                    same = bool(tr) and tr[-1].get("constraint") == so
                    pl = (tr[-1].get("plain") or {}) if tr else {}
                    sy = [s for s in fe.check(step, r, []) if not s.startswith("finish=")]
                    rec(kind="G", step=key, cls=cls, tc=mode, mode=m, variant=variant, tok=tokmode, plain_ok=pl.get("ok"),
                        symptoms=sy, calls=r["calls"], content=r["content"][:160], finish=r["finish"], text=w[:400],
                        same_constraint=same, error=r.get("error"))
            if key not in ("C", "T"):
                continue
            # GX: truncate the admissible text token by token
            fe.ask(be, {"raw": w}, False, extra)
            tr = be.trace()[-1]
            n_tok = tr["n_emit"] - 1
            full = tr["emitted_text"].replace(eos, "").rstrip() if eos else tr["emitted_text"].rstrip()
            truth = step["truth"]["calls"]
            for cut in range(1, n_tok + 1):
                for m, stream in (("ns", False), ("s1", True)):
                    r = fe.ask(be, {"raw": w, "truncate": cut}, stream, extra)
                    emitted = be.trace()[-1]["emitted_text"]
                    emitted = (emitted.replace(eos, "") if eos else emitted).rstrip()
                    if emitted == full:
                        continue
                    got = [(nm, core.loads(ar)) for nm, ar in r["calls"]]
                    sy = []
                    if r["status"] != 200:
                        sy.append(f"http-{r['status']}")
                    for gn, ga in got:
                        if isinstance(ga, tuple):
                            if not stream:
                                sy.append("partial-call-returned-with-invalid-json")
                        elif (gn, ga) not in truth:
                            sy.append("partial-call-returned-with-valid-json-args")
                    if r["status"] == 200 and r["finish"] != "length":
                        sy.append(f"finish={r['finish']}-on-truncated-output")
                    if sy:
                        rec(kind="GX", step=key, tc=mode, mode=m, cut=cut, of=n_tok, symptoms=sorted(set(sy)), calls=r["calls"],
                            finish=r["finish"], tail=emitted[-50:])
    print(f"[{name}] {n} records in {time.time() - t0:.0f}s family={head['family']}", flush=True)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if args[0] == "one":
        one(args[1])
    else:
        names = args[1:] or [x for x in B.ZOO if B.alive(x)]
        os.makedirs(OUT, exist_ok=True)
        for stale in (os.listdir(OUT) if not args[1:] else []):   # full run: results of backends that are not up must not leak in
            if stale.rsplit(".", 1)[0] not in names and stale.endswith((".jsonl", ".err")):
                os.remove(os.path.join(OUT, stale))
        ps = [subprocess.Popen([sys.executable, __file__, "one", x], stderr=open(f"{OUT}/{x}.err", "w")) for x in names]
        for p in ps:
            p.wait()
