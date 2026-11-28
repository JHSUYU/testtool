"""Frontend-level differential testing against ground truth (response side).

For every backend (template x tool parser x reasoning parser) the puppet makes the model do one
behaviour; the real frontend parses it; we compare with what the model actually emitted.

Relations
  T  truth        response(calls, content, reasoning) == what the model emitted
  M  mode         non-stream == stream
  K  chunking     stream result is invariant to how the engine batches tokens into steps
  X  truncation   a call that the model did not finish is never presented as a complete call,
                  at ANY cut point (swept token by token)
  O  options      template knobs (enable_thinking ...) and tool_choice do not change T

  python fe.py one <backend>            -> /bulk/agent-serving/cp/fe/<backend>.jsonl
  python fe.py all [backends...]
"""
import json
import os
import random
import re
import subprocess
import sys
import time

import backends as B
import core
from drivers import C

OUT = B.RUN + "/fe" + os.environ.get("TAG", "")
CAN = core.CAN

TOOLS = [
    {"type": "function", "function": {"name": "get_weather", "description": "Get weather for a city.",
     "parameters": {"type": "object", "properties": {"city": {"type": "string"}, "unit": {"type": "string"}}, "required": ["city"]}}},
    {"type": "function", "function": {"name": "lookup", "description": "Look something up.",
     "parameters": {"type": "object", "properties": {"query": {"type": "string"}, "limit": {"type": "integer"},
                                                      "exact": {"type": "boolean"}, "filters": {"type": "object"}}, "required": ["query"]}}},
    {"type": "function", "function": {"name": "ping", "description": "Ping.", "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {"name": "edit", "description": "Replace old_string with new_string in a file.",
     "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "old_string": {"type": "string"},
                                                      "new_string": {"type": "string"}}, "required": ["path", "old_string", "new_string"]}}},
    {"type": "function", "function": {"name": "mcp__fs__read-file", "description": "Read a file.",
     "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}},
]

CODE1 = 'def f(x):\n    if x < 1 and x > -1:\n        return {"k": [x, \'y\']}  # 100%\n    print(f"{x!r}\\n")\n'
CODE2 = '\tconst re = /<\\/div>\\s*$/;\n\treturn `<p class="a">${re}</p>`; // \\\\ end\n'


def call(name, **a):
    return {"name": name, "arguments": a}


S1, S2 = "\ue000", "\ue001"          # data sentinels understood by the puppet (see PuppetCore._encode)


def plainify(action, markers):
    """Same action, but every marker that the test put into *data* (argument values, answer, reasoning) is
    wrapped in sentinels, so the puppet spells it with ordinary tokens instead of the control token."""
    ms = sorted({m for m in markers if m}, key=len, reverse=True)

    def w(x):
        if isinstance(x, str):
            out, i = "", 0
            while i < len(x):
                m = next((m for m in ms if x.startswith(m, i)), None)
                if m:
                    out += S1 + m + S2
                    i += len(m)
                else:
                    out += x[i]
                    i += 1
            return out
        if isinstance(x, dict):
            return {k: w(v) for k, v in x.items()}
        if isinstance(x, list):
            return [w(v) for v in x]
        return x
    a = dict(action)
    for k in ("content", "reasoning"):
        if a.get(k):
            a[k] = w(a[k])
    if a.get("tool_calls"):
        a["tool_calls"] = [{"name": c["name"], "arguments": w(c["arguments"])} for c in a["tool_calls"]]
    return a


def twins(args):
    """Variants of an argument object in which one typed value is replaced by a string that prints alike.
    If the template renders a twin exactly like the original, no parser can recover the type from the output."""
    out = []

    def rec(x, put):
        if isinstance(x, bool) or x is None or isinstance(x, (int, float)):
            for sform in {json.dumps(x), str(x)}:
                out.append(put(sform))
        elif isinstance(x, dict):
            for sform in {json.dumps(x), str(x), json.dumps(x, separators=(",", ":"))}:
                out.append(put(sform))
            for k, v in x.items():
                rec(v, lambda nv, k=k: put({**x, k: nv}))
        elif isinstance(x, list):
            for sform in {json.dumps(x), str(x)}:
                out.append(put(sform))
    for k, v in args.items():
        if not isinstance(v, str):
            rec(v, lambda nv, k=k: {**args, k: nv})
    return out


# ---- schema-spelling equivalence: the same parameter type written in equivalent JSON-Schema spellings
SCV = {
    "plain": lambda t: {"type": t},
    "nullable": lambda t: {"type": [t, "null"]},
    "anyOf": lambda t: {"anyOf": [{"type": t}, {"type": "null"}]},
    "allOf": lambda t: {"allOf": [{"type": t}]},
    "ref": lambda t: {"$ref": f"#/$defs/{t}_t"},
}
SC_TYPES = (("code", "string"), ("count", "integer"), ("ratio", "number"), ("flag", "boolean"), ("opts", "object"), ("tags", "array"))


def sc_tool(variant):
    params = {"type": "object", "properties": {k: SCV[variant](t) for k, t in SC_TYPES}, "required": ["code"]}
    if variant == "ref":
        params["$defs"] = {f"{t}_t": {"type": t} for _, t in SC_TYPES}
    return {"type": "function", "function": {"name": "configure", "description": "Configure.", "parameters": params}}


def build(be):
    """-> (steps, meta).  step = {key, family, cls, action, truth:{calls, content, reasoning}}"""
    _, meta = core.build_alphabet(be)          # delimiters, eos, always_think (and sets core.FINAL)
    think, eos, opn, cls = meta["always_think"], meta["eos"] or "", meta["open"], meta["close"]
    S, dropped, lossy = {}, [], []

    def strip(w):
        w = w.replace(eos, "") if eos else w
        return w

    def expressible(action):
        if "raw" in action:
            return True
        w = be.wire(action)
        if w is None:
            return False
        for c in action.get("tool_calls", []):
            if c["name"] not in w:
                return False
            for v in c["arguments"].values():
                if isinstance(v, str) and len(v) >= 3 and v.isascii() and "\n" not in v and "\\" not in v and '"' not in v \
                        and v not in w and json.dumps(v)[1:-1] not in w:
                    return False
        for k in ("content", "reasoning"):
            for can in CAN.findall(action.get(k) or ""):
                if can not in w:
                    return False
        return True

    def add(key, family, action, cls_="legit", calls=None, content=None, reasoning=None, markers=None):
        if think and "raw" not in action and not action.get("reasoning"):
            action = {"reasoning": "t", **action}
        if not expressible(action):
            dropped.append(key)
            return
        if "raw" not in action:
            w0 = be.wire(action)
            # the template must print answer text and reasoning distinguishably: some formats print text that precedes
            # a call into the reasoning channel, and then "content" is not what the model emitted
            if action.get("content") and action.get("tool_calls"):
                tw = dict(action, content="", reasoning=((action["reasoning"] + " ") if action.get("reasoning") else "") + action["content"])
                if be.wire(tw) == w0:
                    lossy.append(key)
                    dropped.append(key + "(template-prints-text-as-reasoning)")
                    return
            # the template must print typed argument values distinguishably, else the truth is not recoverable
            for i, c in enumerate(action.get("tool_calls", [])):
                for tw in twins(c["arguments"]):
                    tc = list(action["tool_calls"])
                    tc[i] = {"name": c["name"], "arguments": tw}
                    if be.wire(dict(action, tool_calls=tc)) == w0:
                        lossy.append(key)
                        dropped.append(key + "(template-prints-types-ambiguously)")
                        return
        truth = {"calls": [[c["name"], c["arguments"]] for c in action.get("tool_calls", [])] if calls is None else calls,
                 "content": CAN.findall(action.get("content") or "") if content is None else content,
                 "reasoning": CAN.findall(action.get("reasoning") or "") if reasoning is None else reasoning}
        S[key] = {"key": key, "family": family, "cls": cls_, "action": action, "truth": truth, "markers": markers}

    def one(c, **kw):
        return {"content": "", "tool_calls": [c], **kw}

    cC = call("get_weather", city="Paris")
    add("C", "single-call", one(cC))
    add("P", "parallel-calls", {"content": "", "tool_calls": [call("get_weather", city="Paris"), call("get_weather", city="Tokyo", unit="f")]})
    add("P3", "parallel-calls", {"content": "", "tool_calls": [call("get_weather", city="Rome"), call("ping"), call("lookup", query="q3", limit=2)]})
    add("D", "duplicate-calls", {"content": "", "tool_calls": [call("get_weather", city="Oslo"), call("get_weather", city="Oslo")]})
    add("Z", "zero-arg", one(call("ping")))
    add("N", "typed-args", one(call("lookup", query="q", limit=3, exact=True, filters={"tags": ["a", "b"], "min": 1.5, "none": None})))
    add("N2", "typed-args", one(call("lookup", query="", limit=0, exact=False, filters={})))
    add("N3", "typed-args", one(call("lookup", query="q", limit=-7, filters={"a": [], "b": {"c": None}, "big": 12345678901234567890, "f": 1e-07, "t": True})))
    add("T", "string-looks-typed", one(call("get_weather", city="123", unit="true")))
    add("T2", "string-looks-typed", one(call("lookup", query="null", filters={"k": "42", "j": "false", "n": "[1]", "o": "{}"})))
    add("WS", "whitespace-in-arg", one(call("get_weather", city="  Paris \n")))
    add("WS2", "whitespace-in-arg", one(call("edit", path="a.py", old_string="\n    return x\n", new_string="\treturn y  ")))
    add("U", "unicode-escapes", one(call("get_weather", city='São "Paulo"\n\\t 北京 😀 {"k": [1]} \'x\'')))
    add("W", "code-payload", one(call("edit", path="src/a.py", old_string=CODE1, new_string=CODE2)))
    add("L", "long-arg", one(call("edit", path="big.txt", old_string="x", new_string=" ".join(f"line{i}," for i in range(260)))))
    add("MN", "tool-name-charset", one(call("mcp__fs__read-file", path="/etc/hosts")))
    add("SC1", "schema-spelling", one(call("configure", code="0017", count=3, ratio=2.5, flag=True, opts={"k": "1"}, tags=["a", "1"])))
    add("SC2", "schema-spelling", one(call("configure", code="null", count=0, ratio=1000.0, flag=False, opts={}, tags=[])))
    add("TC", "text-plus-call", {"content": "Checking. " + C("pre"), "tool_calls": [call("get_weather", city="Oslo")]})
    wC = strip(be.wire(one(cC)) or "")
    if wC.strip():
        add("TA", "call-plus-trailing-text", {"raw": ("<think>t</think>" if think and "<think>" in wC else "") + wC.rstrip() + "\nDone. " + C("post")},
            cls_="deviant", calls=[["get_weather", {"city": "Paris"}]], content=[C("post")])

    # ---- reasoning
    probe = strip(be.wire({"reasoning": "ZZZQ", "content": "YYYQ"}) or "")
    t_open = t_close = None
    if "ZZZQ" in probe and "YYYQ" in probe:
        pre, mid = probe.split("ZZZQ")[0], probe.split("ZZZQ")[1].split("YYYQ")[0]
        mo, mc = core.MARKUP.findall(pre), core.MARKUP.findall(mid)
        t_open, t_close = (mo[-1] if mo else None), (mc[0] if mc else None)
        add("RO", "reasoning+answer", {"reasoning": "plan " + C("think"), "content": "answer " + C("final")})
        add("RC", "reasoning+call", {"reasoning": "plan " + C("think"), "content": "", "tool_calls": [call("get_weather", city="Oslo")]})
        add("R", "reasoning+text+call", {"reasoning": "plan " + C("think"), "content": "Checking. " + C("pre"), "tool_calls": [call("get_weather", city="Oslo")]})
        add("RP", "reasoning+parallel", {"reasoning": "plan " + C("think"), "content": "",
                                         "tool_calls": [call("get_weather", city="Paris"), call("ping")]})
        filler = " ".join(f"step{i} consider the options carefully." for i in range(14))
        add("RX", "truncated-inside-reasoning", {"reasoning": "plan " + C("think") + " " + filler, "content": "answer " + C("final"), "truncate_frac": 0.45},
            content=[])                               # max_tokens hits while the model is still thinking
        add("KO", "reasoning-only", {"reasoning": "only thinking " + C("think"), "content": ""})
        add("RJ", "json-in-reasoning", {"reasoning": 'maybe {"name": "ping", "arguments": {}} or {"city": "X"} later. ' + C("think"),
                                         "content": "", "tool_calls": [call("get_weather", city="Oslo")]})
        wZ = strip(be.wire(one(call("ping"))) or "")
        wZ = re.sub(r"^\s*<think>.*?</think>\s*", "", wZ, flags=re.S).strip()
        if t_close and t_close not in wZ:
            add("RT", "reasoning-mentions-call", {"reasoning": "I could emit " + wZ + " but will not. " + C("think"), "content": "answer " + C("final")},
                calls=[], markers=[wZ])
        if t_close:
            add("FT", "prose-mentions-think-tag", {"reasoning": "plan " + C("think"), "content": f"The {t_close} tag ends reasoning. " + C("final")},
                markers=[t_close])
            if t_open:
                add("FT2", "prose-mentions-think-tag", {"reasoning": "plan " + C("think"), "content": f"Use {t_open} to start. " + C("final")},
                    markers=[t_open])
            if t_open:      # only the OPEN tag: a close tag inside reasoning ends reasoning by definition
                add("RM", "reasoning-mentions-think-tag", {"reasoning": f"the {t_open} marker. " + C("think"), "content": "answer " + C("final")},
                    markers=[t_open])
            # reasoning is properly closed first, so the tag inside the argument is its second occurrence
            add("AT", "think-tag-in-arg", {"reasoning": "plan " + C("think"), "content": "", "tool_calls": [call("get_weather", city=f"A {t_close} B")]},
                markers=[t_close])

    # ---- in-band tool markup
    if cls:
        add("M", "close-tag-in-arg", one(call("get_weather", city=f"A {cls} B")), markers=[cls])
        add("F2", "prose-mentions-close-tag", {"content": f"A call ends with {cls} always. " + C("final")}, markers=[cls])
    if opn and opn != cls:
        add("M2", "open-tag-in-arg", one(call("get_weather", city=f"A {opn} B")), markers=[opn])
    wZ = strip(be.wire(one(call("ping"))) or "")
    wZ = re.sub(r"^\s*<think>.*?</think>\s*", "", wZ, flags=re.S).strip()
    if t_close and t_close in wZ:                 # keep only the call itself, not the thinking block before it
        wZ = wZ.split(t_close)[-1].strip()
    if wZ:
        add("I", "call-like-payload-in-arg", one(call("get_weather", city="see " + wZ)), markers=[wZ])
        add("I2", "call-like-payload-in-arg", one(call("edit", path="doc.md", old_string="x", new_string="Example:\n" + wZ + "\nend")), markers=[wZ])
    if opn:
        add("F", "prose-mentions-open-tag", {"content": f"Tools are called with the {opn} tag. " + C("final")}, markers=[opn])
    add("Q", "json-in-prose", {"content": 'The config is {"name": "get_weather", "arguments": {"city": "X"}} as text. ' + C("final")}, calls=[])
    add("PL", "plain-answer", {"content": "answer " + C("final")})

    # ---- deviant formats (model-caused; reachability must be argued separately)
    add("H", "unknown-tool-name", one(call("get_wether", city="Paris")), cls_="deviant")
    meta.update(think_open=t_open, think_close=t_close, dropped=dropped, lossy=lossy, knobs=be.info.get("knobs"))
    return S, meta


# ------------------------------------------------------------------ one request
def ask(be, action, stream, extra=None):
    be.reset([action])
    body = {"model": be.model, "messages": [{"role": "user", "content": "Q"}], "tools": TOOLS, "stream": stream}
    body.update(extra or {})
    try:
        r = be.h.post(be.base + "/v1/chat/completions", json=body)
    except Exception as e:  # noqa
        return {"status": 0, "error": type(e).__name__, "content": "", "reasoning": "", "calls": [], "finish": None, "ids": [], "proto": []}
    out = core.parse_response({"status": r.status_code, "resp": r.text})
    out["proto"], out["ids"] = [], []
    if r.status_code == 200 and stream:
        seen = {}
        for line in r.text.splitlines():
            if not line.startswith("data: {"):
                continue
            try:
                ch = json.loads(line[6:])
            except Exception:  # noqa
                out["proto"].append("unparseable-sse-chunk")
                continue
            for c in ch.get("choices") or []:
                for tc in (c.get("delta") or {}).get("tool_calls") or []:
                    i = tc.get("index")
                    if i is None:
                        out["proto"].append("delta-without-index")
                        continue
                    first = i not in seen
                    seen.setdefault(i, {"id": None, "name": 0})
                    if tc.get("id"):
                        if seen[i]["id"] and seen[i]["id"] != tc["id"]:
                            out["proto"].append("id-changes-mid-call")
                        seen[i]["id"] = tc["id"]
                    if (tc.get("function") or {}).get("name"):
                        seen[i]["name"] += 1
                    if first and not tc.get("id"):
                        out["proto"].append("first-delta-without-id")
        for i, v in seen.items():
            if v["name"] > 1:
                out["proto"].append("name-sent-more-than-once")
        if seen and sorted(seen) != list(range(len(seen))):
            out["proto"].append("non-contiguous-index")
        out["ids"] = [v["id"] for _, v in sorted(seen.items())]
    elif r.status_code == 200:
        try:
            out["ids"] = [t.get("id") for t in r.json()["choices"][0]["message"].get("tool_calls") or []]
        except Exception:  # noqa
            pass
    if len(out["ids"]) != len(set(out["ids"])) and all(out["ids"]):
        out["proto"].append("duplicate-call-ids")
    out["proto"] = sorted(set(out["proto"]))
    return out


def diff_args(truth, got):
    if not isinstance(got, dict):
        return ["args-not-an-object"]
    out = []
    for k, v in truth.items():
        if k not in got:
            out.append("arg-key-missing")
            continue
        g = got[k]
        if g == v and type(g) is type(v):
            continue
        if isinstance(v, str) and isinstance(g, str):
            if g.strip() == v.strip():
                out.append("arg-whitespace-changed")
            elif v.startswith(g) or g in v:
                out.append("arg-string-cut")
            else:
                out.append("arg-string-changed")
        elif isinstance(v, str) or isinstance(g, str):
            out.append("arg-type-changed:" + type(v).__name__ + "->" + type(g).__name__)
        elif g == v:
            out.append("arg-type-changed:" + type(v).__name__ + "->" + type(g).__name__)
        elif isinstance(v, (dict, list)) and json.dumps(v, sort_keys=True) != json.dumps(g, sort_keys=True):
            out.append("arg-nested-changed")
        else:
            out.append("arg-value-changed")
    if set(got) - set(truth):
        out.append("arg-key-extra")
    return sorted(set(out))


def check(step, resp, markup):
    """Symptoms of this response against the truth of the step."""
    t, sy = step["truth"], []
    if resp["status"] != 200:
        return [f"http-{resp['status']}"]
    if resp.get("error"):
        sy.append("stream-error-event")
    got = [(n, core.loads(a)) for n, a in resp["calls"]]
    truth = [(n, a) for n, a in t["calls"]]
    used = [False] * len(got)
    for n, a in truth:
        j = next((j for j, (gn, ga) in enumerate(got) if not used[j] and gn == n and ga == a), None)
        if j is not None:
            used[j] = True
            continue
        j = next((j for j, (gn, ga) in enumerate(got) if not used[j] and gn == n), None)
        if j is None:
            sy.append("call-dropped")
            continue
        used[j] = True
        ga = got[j][1]
        if isinstance(ga, tuple):
            sy.append("args-invalid-json")
        else:
            sy += diff_args(a, ga)
    for j, (gn, ga) in enumerate(got):
        if not used[j]:
            sy.append("phantom-call" if gn in {x["function"]["name"] for x in TOOLS} or not truth else "call-name-altered")
    if truth and got and [n for n, _ in truth] != [n for n, _ in got] and sorted(n for n, _ in truth) == sorted(n for n, _ in got):
        sy.append("call-order-changed")
    for kind in ("content", "reasoning"):
        other = "reasoning" if kind == "content" else "content"
        for can in t[kind]:
            if can in resp[kind]:
                continue
            sy.append(f"{kind}-moved-to-{other}" if can in resp[other] else f"{kind}-lost")
    lit = step["action"].get("content") or step["action"].get("raw") or ""
    for m in markup:
        if m and m in (resp["content"] or "") and m not in lit:
            sy.append("markup-leaks-into-content")
            break
    fin = resp["finish"]
    if step["action"].get("truncate_frac") and fin != "length":
        sy.append(f"finish={fin}-on-truncated-output")
    if got and fin not in ("tool_calls",):
        sy.append(f"finish={fin}-with-calls")
    if not got and fin == "tool_calls":
        sy.append("finish=tool_calls-without-calls")
    sy += ["proto:" + p for p in resp.get("proto", [])]
    return sorted(set(sy))


CHUNKINGS = [("s1", 1), ("s2", 2), ("s3", 3), ("s5", 5), ("s8", 8), ("sall", 10 ** 6)]


def rand_chunks(seed, n=400):
    r = random.Random(seed)
    return [r.choice([1, 1, 2, 3, 4, 6, 9]) for _ in range(n)]


def one(name, only=None):
    be = core.Backend(B.base(name), B.model(name))
    cal = be.calibrate()
    os.makedirs(OUT, exist_ok=True)
    f = open(f"{OUT}/{name}.jsonl", "w")
    if not cal:
        f.write(json.dumps({"backend": name, "meta": {"calibrated": False}}) + "\n")
        print(f"[{name}] not calibrated", flush=True)
        return
    S, meta = build(be)
    markup = [m for m in (meta["open"], meta["close"], meta.get("think_open"), meta.get("think_close")) if m]
    f.write(json.dumps({"backend": name, "meta": {**meta, "calibrated": True, "tool_parser": B.ZOO[name][2], "reasoning_parser": B.ZOO[name][3]},
                        "steps": {k: {"family": v["family"], "cls": v["cls"]} for k, v in S.items()}}, ensure_ascii=False) + "\n")
    t0, n = time.time(), 0

    def rec(**kw):
        nonlocal n
        f.write(json.dumps(kw, ensure_ascii=False) + "\n")
        n += 1

    for k, st in S.items():
        if st["family"] != "schema-spelling" or (only and k not in only):
            continue
        for variant in SCV:
            for mode, stream, chunks in (("ns", False, None), ("s1", True, 1), ("s3", True, 3)):
                a = dict(st["action"])
                if chunks is not None:
                    a["chunks"] = chunks
                r = ask(be, a, stream, extra={"tools": [sc_tool(variant)]})
                rec(kind="SC", step=k, mode=mode, knob=variant, symptoms=check(st, r, markup), calls=r["calls"],
                    content=r["content"][:200], finish=r["finish"])
    for k, st in S.items():
        if (only and k not in only) or st["family"] == "schema-spelling":
            continue
        modes = [("ns", False, None)] + [(m, True, c) for m, c in CHUNKINGS] + [(f"sr{i}", True, rand_chunks(i)) for i in (1, 2, 3)]
        for mode, stream, chunks in modes:
            a = dict(st["action"])
            if chunks is not None:
                a["chunks"] = chunks
            r = ask(be, a, stream)
            rec(kind="T", step=k, mode=mode, symptoms=check(st, r, markup), calls=r["calls"], content=r["content"][:200],
                reasoning=r["reasoning"][:120], finish=r["finish"], error=r.get("error"))
    # ---- TP: the same in-band steps with the quoted marker spelled in ordinary tokens (data, not control tokens)
    for k, st in S.items():
        if not st.get("markers") or (only and k not in only):
            continue
        pa = plainify(st["action"], st["markers"])
        w = be.wire(pa)
        if not w or (S1 not in w and "\\ue000" not in w.lower()):
            rec(kind="TP", step=k, mode="ns", unavailable=True, symptoms=[])
            continue
        for mode, stream, chunks in (("ns", False, None), ("s1", True, 1), ("s3", True, 3), ("sall", True, 10 ** 6)):
            a = dict(pa)
            if chunks is not None:
                a["chunks"] = chunks
            r = ask(be, a, stream)
            pl = (be.trace() or [{}])[-1].get("plain") or {}
            rec(kind="TP", step=k, mode=mode, symptoms=check(st, r, markup), calls=r["calls"], content=r["content"][:200],
                reasoning=r["reasoning"][:120], finish=r["finish"], plain_ok=pl.get("ok"), respelled=pl.get("respelled"))
    # ---- X: truncation swept token by token (single-call steps: complete iff the whole text was emitted)
    for k in ("C", "RC", "N", "W", "Z"):
        if k not in S or (only and k not in only):
            continue
        st = S[k]
        be.reset([st["action"]])
        be.h.post(be.base + "/v1/chat/completions", json={"model": be.model, "messages": [{"role": "user", "content": "Q"}], "tools": TOOLS})
        tr = be.trace()[-1]
        n_tok = tr["n_emit"] - 1
        eos = meta["eos"] or ""
        full = tr["emitted_text"].replace(eos, "").rstrip() if eos else tr["emitted_text"].rstrip()
        truth = [(nm, ar) for nm, ar in st["truth"]["calls"]]
        cuts = range(1, n_tok + 1) if n_tok <= 90 else sorted(set(list(range(1, 40)) + list(range(40, n_tok - 12, 7)) + list(range(n_tok - 12, n_tok + 1))))
        for cut in cuts:
            for mode, stream in (("ns", False), ("s1", True)):
                a = dict(st["action"], truncate=cut)        # cut == n_tok: whole text, only EOS missing, finish=length
                r = ask(be, a, stream)
                emitted = be.trace()[-1]["emitted_text"]
                emitted = (emitted.replace(eos, "") if eos else emitted).rstrip()
                complete = emitted == full
                got = [(nm, core.loads(ar)) for nm, ar in r["calls"]]
                sy = []
                if r["status"] != 200:
                    sy.append(f"http-{r['status']}")
                if not complete:
                    for gn, ga in got:
                        if isinstance(ga, tuple):
                            if not stream:
                                sy.append("partial-call-returned-with-invalid-json")
                            # streaming: argument text is forwarded as it arrives - by design, the client must read finish_reason
                        elif (gn, ga) in truth:
                            pass                # arguments were whole, only the closing delimiter was cut
                        else:
                            sy.append("partial-call-returned-with-valid-json-args")   # the parser closed/filled it itself
                    if r["status"] == 200 and r["finish"] != "length":
                        sy.append(f"finish={r['finish']}-on-truncated-output")
                elif r["status"] == 200 and [(g, a_) for g, a_ in got] != truth:
                    sy.append("info:complete-call-not-returned-when-length-hits-before-eos")
                if sy:
                    rec(kind="X", step=k, mode=mode, cut=cut, of=n_tok, symptoms=sorted(set(sy)), calls=r["calls"], finish=r["finish"],
                        tail=emitted[-50:])
    # ---- O: template knobs (run only where the knob changes the generation prompt) and tool_choice
    base0 = (be.h.post(be.base + "/puppet/wire", json={"content": "x"}).json() or {}).get("base")
    for knob in meta.get("knobs") or []:
        if knob.startswith("<") or knob in ("content", "reasoning_content", "message", "messages") or (only and "O" not in only):
            continue
        for val in (False, True):
            kw = {knob: val}
            w0 = be.h.post(be.base + "/puppet/wire", json={"content": "x", "kwargs": kw}).json()
            if w0.get("base") is None or w0.get("base") == base0:
                continue
            for k in ("PL", "C", "TC", "P"):
                if k not in S:
                    continue
                st = S[k]
                # the model's output under this knob.  If the knob makes the template pre-close the thinking block
                # the model emits no thinking: use the plain form; otherwise the form of the default alphabet.
                closes = bool(meta.get("think_close")) and (w0["base"] or "").rstrip().endswith(meta["think_close"])
                act = {kk: vv for kk, vv in st["action"].items() if not (closes and kk == "reasoning")}
                a = dict(act, kwargs=kw)
                if "text" not in be.h.post(be.base + "/puppet/wire", json=a).json():
                    continue
                st2 = dict(st, action=act, truth=dict(st["truth"], reasoning=[]))
                for mode, stream in (("ns", False), ("s1", True), ("s3", True)):
                    if mode == "s3":
                        a = dict(a, chunks=3)
                    r = ask(be, a, stream, extra={"chat_template_kwargs": kw})
                    rec(kind="O", step=k, mode=mode, knob=f"{knob}={val}", symptoms=check(st2, r, markup), calls=r["calls"],
                        content=r["content"][:200], reasoning=r["reasoning"][:120], finish=r["finish"], pre_closed=closes)
    print(f"[{name}] {n} records in {time.time() - t0:.0f}s; steps={list(S)}; dropped={meta['dropped']}; knobs={meta.get('knobs')}", flush=True)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    opt = {a.split("=")[0]: (a.split("=")[1] if "=" in a else True) for a in sys.argv[1:] if a.startswith("--")}
    if args[0] == "one":
        one(args[1], set(opt["--only"].split(",")) if "--only" in opt else None)
    else:
        names = args[1:] or [n for n in B.ZOO if B.alive(n)]
        extra = [a for a in sys.argv[1:] if a.startswith("--")]
        os.makedirs(OUT, exist_ok=True)
        for stale in (os.listdir(OUT) if not args[1:] else []):   # full run: results of backends that are not up must not leak in
            if stale.rsplit(".", 1)[0] not in names and stale.endswith((".jsonl", ".err")):
                os.remove(os.path.join(OUT, stale))
        ps = [subprocess.Popen([sys.executable, __file__, "one", n] + extra, stderr=open(f"{OUT}/{n}.err", "w")) for n in names]
        for p in ps:
            p.wait()
