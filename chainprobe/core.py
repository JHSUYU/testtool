"""chainprobe core: scenario generation (derived from the backend's own wire format),
graded oracles with ground truth from the puppet, and two-boundary attribution.

Severity
  S1  wrong action / silent wrong result on LEGIT model behaviour, or a tool executed
      that the model never completely asked for
  S2  model-visible information loss (template-relative), or a fault returned as success
  S3  byte drift only (whitespace) - affects prefix caching, not semantics
  INFO loud failure after an injected fault (acceptable)
"""
import copy
import json
import re

import httpx

from drivers import C, canon, result

FINAL = {"content": "final " + C("final")}
MARKUP = re.compile(r"<\|[^|<>\n]{1,40}\|>|<｜[^｜\n]{1,40}｜>|</?[A-Za-z_][\w:\-]{1,40}>|\[/?[A-Z_]{3,30}\]")
CAN = re.compile(r"CANARY_\w+?_XQZ")


def call(name, **args):
    return {"name": name, "arguments": args}


class Backend:
    def __init__(self, base, model):
        self.base, self.model = base, model
        self.h = httpx.Client(timeout=60)
        self.info = self.h.get(base + "/puppet/info").json()

    def wire(self, action):
        """The model's native wire text for this action, or None if the template refuses it."""
        return self.h.post(self.base + "/puppet/wire", json=action).json().get("text")

    def calibrate(self):
        """Templates differ in how an assistant tool-call turn must be spelled (content ""/null/absent,
        call-id format).  Pick the spelling that the frontend's own parser reads back as the same call."""
        probe = {"content": "", "tool_calls": [{"name": "get_weather", "arguments": {"city": "Paris"}}]}
        body = {"model": self.model, "messages": [{"role": "user", "content": "x"}],
                "tools": [{"type": "function", "function": {"name": "get_weather", "description": "d",
                           "parameters": {"type": "object", "properties": {"city": {"type": "string"}}}}}]}
        import itertools
        for am, ids, cm in itertools.product(("dict", "json"), ("call{i:05d}", "functions.{name}:{i}"), ("empty", "none", "omit")):
            if True:
                cfg = self.h.post(self.base + "/puppet/config", json={"content_mode": cm, "id_style": ids, "args_mode": am}).json()
                if not self.wire(probe):
                    continue
                self.reset([probe])
                r = self.h.post(self.base + "/v1/chat/completions", json=body)
                try:
                    tc = r.json()["choices"][0]["message"].get("tool_calls") or []
                    if len(tc) == 1 and tc[0]["function"]["name"] == "get_weather" and json.loads(tc[0]["function"]["arguments"]) == {"city": "Paris"}:
                        return cfg
                except Exception:  # noqa
                    pass
        self.h.post(self.base + "/puppet/config", json={"content_mode": "empty", "id_style": "call{i:05d}", "args_mode": "dict"})
        return None

    def needs_think(self):
        """Some reasoning parsers treat everything before the end-of-thinking marker as reasoning, because the
        real model always thinks first.  Detect that: does a plain answer come back as content?"""
        body = {"model": self.model, "messages": [{"role": "user", "content": "x"}]}
        self.reset([{"content": "plain " + C("final")}])
        m = self.h.post(self.base + "/v1/chat/completions", json=body).json()["choices"][0]["message"]
        if C("final") in (m.get("content") or ""):
            return False
        self.reset([{"reasoning": "t", "content": "plain " + C("final")}])
        m = self.h.post(self.base + "/v1/chat/completions", json=body).json()["choices"][0]["message"]
        return C("final") in (m.get("content") or "")


    def reset(self, actions):
        self.h.post(self.base + "/puppet/reset")
        self.h.post(self.base + "/puppet/script", json={"rules": [{"match": None, "actions": copy.deepcopy(actions)}], "default": FINAL})

    def trace(self):
        return self.h.get(self.base + "/puppet/trace").json()

    def http(self):
        return self.h.get(self.base + "/puppet/http").json()


# ------------------------------------------------------------------ scenario
def build_alphabet(be):
    """Step types.  Everything format-specific is derived from the backend's own template."""
    S = {}

    think = be.needs_think()

    def add(key, action, required=(), allowed=(), fault=False, known=True):
        if think and "raw" not in action and not action.get("reasoning"):
            action = {"reasoning": "t", **action}
        S[key] = dict(key=key, action=action, required=[(c["name"], canon(c["name"], c["arguments"])) for c in required],
                      allowed=[(c["name"], canon(c["name"], c["arguments"])) for c in allowed], fault=fault, known=known)

    def one(c, **extra):
        return {"content": "", "tool_calls": [c], **extra}

    eos = be.info.get("eos") or ""
    cC = call("get_weather", city="Paris")
    wC = be.wire(one(cC)) or ""
    body = wC.replace(eos, "") if eos else wC
    body = re.sub(r"^\s*<think>.*?</think>\s*", "", body, flags=re.S)
    marks = [m for m in MARKUP.findall(body) if m != eos]
    opn, cls = (marks[0], marks[-1]) if marks else (None, None)

    add("C", one(cC), required=[cC])
    p = [call("get_weather", city="Paris"), call("get_weather", city="Tokyo", unit="f")]
    add("P", {"content": "", "tool_calls": p}, required=p)
    d = [call("get_weather", city="Oslo"), call("get_weather", city="Oslo")]
    add("D", {"content": "", "tool_calls": d}, required=d)
    cR = call("get_weather", city="Oslo")
    r = {"reasoning": "plan " + C("think"), "content": "Checking. " + C("pre"), "tool_calls": [cR]}
    wR = be.wire(r)
    if wR is None:                      # some templates refuse text + thinking + call together
        r["content"] = ""
        wR = be.wire(r) or ""
    if C("think") not in wR:
        r.pop("reasoning")
    if C("pre") not in wR:
        r["content"] = ""
    if r.get("reasoning") or r["content"]:
        add("R", r, required=[cR])
    cN = call("lookup", query="q", limit=3, exact=True, filters={"tags": ["a", "b"], "min": 1.5, "none": None})
    add("N", one(cN), required=[cN])
    cZ = call("ping")
    add("Z", one(cZ), required=[cZ])
    cU = call("get_weather", city='São "Paulo"\n\\t 北京 😀 {"k": [1]} \'x\'')
    add("U", one(cU), required=[cU])
    if cls:
        cM = call("get_weather", city=f"A {cls} B")
        add("M", one(cM), required=[cM])
    if opn and opn != cls:
        cM2 = call("get_weather", city=f"A {opn} B")
        add("M2", one(cM2), required=[cM2])
    wZ = be.wire(one(cZ)) or ""
    wZ = re.sub(r"^\s*<think>.*?</think>\s*", "", wZ.replace(eos, "") if eos else wZ, flags=re.S).strip()
    cI = call("get_weather", city="see " + wZ)
    add("I", one(cI), required=[cI])                       # payload that looks like another call
    if opn:
        add("F", {"content": f"Tools are called with the {opn} tag. " + C("final")})
    cX = call("get_weather", city="Paris", unit="f")
    add("X1", one(cX, truncate_frac=0.4), fault=True)
    add("X2", one(cX, truncate_frac=0.75), fault=True)
    add("X3", one(cX, truncate_frac=0.999), allowed=[cX], fault=True)       # complete text, only EOS missing
    add("XP", {"content": "", "tool_calls": p, "truncate_frac": 0.8}, allowed=[p[0]], fault=True)
    add("E", {"raw": ""}, fault=True)
    k = {"reasoning": "only thinking " + C("think"), "content": ""}
    if C("think") in (be.wire(k) or ""):
        add("K", k, fault=True)
    j = body.rstrip()
    j = j[:j.rfind("}")] + j[j.rfind("}") + 1:] if "}" in j else j[:-3]
    add("J", {"raw": j}, allowed=[cC], fault=True)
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
                if isinstance(v, str) and len(v) >= 3 and v.isascii() and "\n" not in v and v not in w and json.dumps(v)[1:-1] not in w:
                    return False
        return True
    dropped = [k for k, v in S.items() if not expressible(v["action"])]
    S = {k: v for k, v in S.items() if k not in dropped}       # what the template refuses or cannot express
    add("G", one(cC, error_after=5), fault=True)
    add("H", one(call("get_wether", city="Paris")), fault=True, known=False)
    add("B", one({"name": "get_weather", "arguments": {"city": ["Paris"], "extra": 1}}), fault=True, known=False)
    global FINAL
    FINAL = {"reasoning": "t", "content": "final " + C("final")} if think else {"content": "final " + C("final")}
    meta = {"open": opn, "close": cls, "eos": eos, "wire_C": wC, "always_think": think, "inexpressible": dropped}
    return S, meta


def schedules(S, pairs=("C", "R", "P")):
    keys = list(S)
    out = [()] + [(k,) for k in keys]
    out += [(a, b) for a in keys for b in pairs if b in S]
    return out


# ------------------------------------------------------------------ observation helpers
def parse_response(rec):
    """Frontend response at the HTTP boundary -> {content, reasoning, calls, finish}."""
    out = {"status": rec["status"], "content": "", "reasoning": "", "calls": [], "finish": None}
    if rec["status"] != 200:
        out["error"] = rec["resp"][:300]
        return out
    txt = rec["resp"]
    if txt.lstrip().startswith("data:"):
        acc = {}
        for line in txt.splitlines():
            if not line.startswith("data: ") or line.strip() == "data: [DONE]":
                continue
            try:
                ch = json.loads(line[6:])
            except Exception:  # noqa
                continue
            if ch.get("error"):
                out["error"] = json.dumps(ch["error"])[:300]
            for c in ch.get("choices") or []:
                out["finish"] = c.get("finish_reason") or out["finish"]
                dl = c.get("delta") or {}
                out["content"] += dl.get("content") or ""
                out["reasoning"] += dl.get("reasoning") or dl.get("reasoning_content") or ""
                for tc in dl.get("tool_calls") or []:
                    a = acc.setdefault(tc.get("index", 0), {"name": "", "arguments": ""})
                    f = tc.get("function") or {}
                    a["name"] += f.get("name") or ""
                    a["arguments"] += f.get("arguments") or ""
        out["calls"] = [(a["name"], a["arguments"]) for _, a in sorted(acc.items())]
    else:
        try:
            ch = json.loads(txt)["choices"][0]
        except Exception:  # noqa
            out["error"] = txt[:300]
            return out
        m = ch["message"]
        out.update(finish=ch.get("finish_reason"), content=m.get("content") or "",
                   reasoning=m.get("reasoning") or m.get("reasoning_content") or "",
                   calls=[(t["function"]["name"], t["function"]["arguments"]) for t in m.get("tool_calls") or []])
    return out


def loads(s):
    try:
        return json.loads(s)
    except Exception:  # noqa
        return ("<<unparseable>>", s)


def frontend_faithful(step, resp):
    """Did the frontend's response represent what the model emitted?  -> list of discrepancies."""
    a, bad = step["action"], []
    truth = [(c["name"], c["arguments"]) for c in a.get("tool_calls", [])]
    got = [(n, loads(s)) for n, s in resp["calls"]]
    if truth != got:
        bad.append("tool_calls")
    for kind, text in (("content", a.get("content") or ""), ("reasoning", a.get("reasoning") or "")):
        for can in CAN.findall(text):
            if can not in resp[kind]:
                bad.append(kind + ("-moved" if can in resp["content"] + resp["reasoning"] else "-lost"))
    return sorted(set(bad))


def norm(s):
    return "".join(s.split())


def kind_of(can):
    for k, v in (("think", "reasoning"), ("pre", "pre-call-text"), ("res", "tool-result"), ("final", "final"), ("user", "user"), ("sys", "system")):
        if can.startswith("CANARY_" + k):
            return v
    return "other"


def snippet(a, b, w=70):
    n = 0
    while n < min(len(a), len(b)) and a[n] == b[n]:
        n += 1
    return {"expected": a[max(0, n - 25):n + w], "actual": b[max(0, n - 25):n + w]}


# ------------------------------------------------------------------ the run + oracles
def run_one(be, driver_run, EXEC, steps, question, timeout=90):
    import signal
    be.reset([s["action"] for s in steps] + [FINAL])
    EXEC.clear()
    out = err = None

    def _alarm(*_):
        raise TimeoutError("run exceeded time limit")
    signal.signal(signal.SIGALRM, _alarm)
    signal.alarm(timeout)
    try:
        out = driver_run(question)
    except BaseException as e:  # noqa
        if isinstance(e, KeyboardInterrupt):
            raise
        err = f"{type(e).__name__}: {str(e)[:300]}".replace("\n", " ")
    finally:
        signal.alarm(0)
    execd = [(n, dict(a)) for n, a in EXEC]
    trace, http = be.trace(), be.http()
    http = [h for h in http if h["path"].endswith("/chat/completions")]
    by_seq = {h["seq"]: h for h in http}
    V = []
    legit = not any(s["fault"] for s in steps)

    def add(sev, oracle, label, blame="?", **detail):
        V.append({"sev": sev, "oracle": oracle, "label": label, "blame": blame, "detail": detail})

    # what the frontend said at each model step
    resps = []
    for i, tr in enumerate(trace):
        h = by_seq.get(tr.get("http"))
        resps.append(parse_response(h) if h else None)
    reached = steps[:len(trace)]

    def blame_for(i):
        if i is None or i >= len(reached) or resps[i] is None or not reached[i]["known"] or "raw" in reached[i]["action"]:
            return "?"
        if trace[i]["finish"].lower().endswith("stop"):
            return "frontend" if frontend_faithful(reached[i], resps[i]) else "framework"
        return "?"

    # ---- fidelity: executed == completely emitted
    required = [(i, c) for i, s in enumerate(reached) for c in s["required"]]
    allowed = [(i, c) for i, s in enumerate(reached) for c in s["allowed"]]
    pool = required + allowed
    unmatched_req = list(required)
    for ex in execd:
        hit = next((p for p in pool if p[1] == ex), None)
        if hit:
            pool.remove(hit)
            if hit in unmatched_req:
                unmatched_req.remove(hit)
            continue
        src = next((i for i, s in enumerate(reached) for c in s["action"].get("tool_calls", []) if c["name"] == ex[0]), None)
        if src is not None and reached[src]["fault"]:
            r = resps[src] or {}
            add("S1", "fidelity", "executed a call the model never completed", blame="frontend+framework",
                step=reached[src]["key"], executed=ex, frontend_finish=r.get("finish"), frontend_calls=r.get("calls"))
        elif src is not None:
            add("S1", "fidelity", "executed with altered arguments", blame=blame_for(src), step=reached[src]["key"], executed=ex,
                asked=reached[src]["action"]["tool_calls"], frontend_calls=(resps[src] or {}).get("calls"))
        else:
            add("S1", "fidelity", "executed a call nobody asked for", executed=ex)
    altered = {v["detail"].get("step") for v in V}
    for i, c in unmatched_req:
        if reached[i]["key"] in altered:
            continue        # same root cause already reported as an altered/phantom execution
        r = resps[i] or {}
        add("S1" if not err else "INFO" if not legit else "S1", "fidelity",
            "complete call never executed" + ("" if not err else " (run failed loudly)"), blame=blame_for(i),
            step=reached[i]["key"], frontend_finish=r.get("finish"), frontend_calls=r.get("calls"), frontend_content=(r.get("content") or "")[:120])

    # ---- outcome
    rejected = [h for h in http if not h["ref"] and h["status"] and h["status"] >= 400]
    if err:
        lab = "exception"
        if rejected and rejected[-1]["status"] == 400:
            lab = "backend rejected the history the chain built"
        elif "runaway" in err or "Max turns" in err or "ecursion" in err:
            lab = "runaway loop"
        add("S1" if legit else "INFO", "outcome", lab + ("" if legit else " after injected fault"),
            blame="?", error=err[:200], server=(rejected[-1]["resp"][:200] if rejected else None))
    elif C("final") not in str(out):
        o = (out or "") if isinstance(out, str) else str(out)
        what = "empty" if not o.strip() else "raw markup" if MARKUP.search(o) else "other text"
        add("S1" if legit else "S2", "outcome", f"returned success with {what} instead of the model's answer"
            + ("" if legit else " (fault laundered)"), blame="?", out=o[:160], steps=[s["key"] for s in reached])

    # ---- template-relative: what the model sees vs what it should see
    refs = []
    if trace and trace[0].get("http") in by_seq:
        try:
            body0 = json.loads(by_seq[trace[0]["http"]]["req"])
        except Exception:  # noqa
            body0 = None
        true_msgs, n_id = [], 0
        for t in range(1, len(trace)):
            s = reached[t - 1] if t - 1 < len(reached) else None
            if body0 is None or s is None or not s["known"] or s["fault"] or not trace[t - 1]["finish"].lower().endswith("stop"):
                break
            try:
                body_t = json.loads(by_seq[trace[t]["http"]]["req"])
            except Exception:  # noqa
                break
            ids = [tc.get("id") for m in body_t["messages"] if m.get("role") == "assistant" for tc in m.get("tool_calls") or []]
            a = s["action"]
            am = {"role": "assistant", "content": a.get("content") or ""}
            if a.get("reasoning"):
                am["reasoning"] = am["reasoning_content"] = a["reasoning"]
            tms = []
            if a.get("tool_calls"):
                am["tool_calls"] = []
                for c in a["tool_calls"]:
                    cid = ids[n_id] if n_id < len(ids) and ids[n_id] else f"call{n_id:05d}"
                    n_id += 1
                    am["tool_calls"].append({"id": cid, "type": "function", "function": {"name": c["name"], "arguments": json.dumps(c["arguments"], ensure_ascii=False)}})
                    tms.append({"role": "tool", "tool_call_id": cid, "content": result(c["name"], canon(c["name"], c["arguments"]))})
            true_msgs += [am] + tms
            body = {k: v for k, v in body_t.items() if k not in ("messages", "stream", "stream_options", "max_tokens", "max_completion_tokens", "n")}
            body.update(messages=body0["messages"] + copy.deepcopy(true_msgs), max_tokens=1)
            r = be.h.post(be.base + "/v1/chat/completions", json=body, headers={"X-Puppet-Ref": "1"})
            refs.append((t, r.status_code, r.text[:300]))
        if refs:
            ref_prompts = [x["prompt_text"] for x in be.trace() if x.get("ref")]
            k = 0
            for t, status, text in refs:
                if status != 200:
                    add("S1", "template-relative", "backend rejects the faithful history of its own model's output", blame="frontend",
                        step=reached[t - 1]["key"], server=text[:200])
                    continue
                exp, act = ref_prompts[k], trace[t]["prompt_text"]
                k += 1
                if exp == act:
                    continue
                ce, ca = set(CAN.findall(exp)), set(CAN.findall(act))
                lost, extra = sorted({kind_of(c) for c in ce - ca}), sorted({kind_of(c) for c in ca - ce})
                if not lost and not extra and norm(MARKUP.sub("", exp)) == norm(MARKUP.sub("", act)):
                    add("S3", "template-relative", "byte drift (whitespace / empty markup only)", blame=blame_for(t - 1), step=reached[t - 1]["key"])
                else:
                    lab = ("model lost: " + ",".join(lost) if lost else "") + (" model got extra: " + ",".join(extra) if extra else "")
                    add("S2", "template-relative", lab.strip() or "history altered", blame=blame_for(t - 1),
                        step=reached[t - 1]["key"], **snippet(exp, act))
    return {"out": (out if isinstance(out, str) else str(out))[:200] if out is not None else None, "err": err, "exec": execd,
            "n_model_calls": len([t for t in trace if not t.get("ref")]),
            "resps": [None if r is None else {"finish": r["finish"], "calls": r["calls"], "content": r["content"][:160],
                                              "reasoning": r["reasoning"][:80], "status": r["status"]} for r in resps],
            "finish": [t["finish"] for t in trace if not t.get("ref")], "violations": V}
