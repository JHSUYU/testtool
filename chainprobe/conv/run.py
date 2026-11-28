"""Run conversations through unmodified frameworks on puppet-backed frontends and check the invariants.

  python -m conv.run one <framework> <topology> <lead-backend> <helper-backend> [--stream] [--compact] [--only a,b]
  python -m conv.run matrix [--pairs same|cross|all] [--fw a,b]      (frameworks available in this interpreter)
Results: /bulk/agent-serving/cp/conv/<framework>__<topology>__<lead>__<helper>__<mode>.jsonl
         one line per conversation: violations + a compact trace; requests are also saved to the corpus for replay.
"""
import hashlib
import json
import os
import signal
import subprocess
import sys
import time

import httpx

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import backends as B  # noqa: E402
import core  # noqa: E402

from . import check as K  # noqa: E402
from . import common as M  # noqa: E402
from . import dialects as DL  # noqa: E402
from . import drivers as D  # noqa: E402
from . import scenarios as SC  # noqa: E402

OUT = B.RUN + "/conv" + os.environ.get("TAG", "")
CORPUS = B.RUN + "/conv_corpus" + os.environ.get("TAG", "")
DEFAULT = {"content": "default " + M.C("default")}
SUMMARY = {"content": "summary " + M.C("summary")}


class Side:
    """One backend as seen by the runner: puppet control + what its format can express."""

    def __init__(self, name):
        self.name, self.base, self.model = name, B.base(name), B.model(name)
        self.be = core.Backend(self.base, self.model)
        self.h = httpx.Client(timeout=60)
        cache = f"{B.RUN}/conv_cal/{name}.json"
        two = {"content": "", "tool_calls": [M.call("get_weather", city="A"), M.call("ping")]}
        if os.path.exists(cache):                       # calibration is a property of the backend: do it once
            c = json.load(open(cache))
            self.cal, self.always_think, self.reasoning = c["cal"], c["always_think"], c["reasoning"]
            if self.cal:
                self.h.post(self.base + "/puppet/config", json=self.cal)
            if "parallel" not in c:                     # can this format spell two calls in one turn at all?
                c["parallel"] = self.be.wire(two) is not None
                json.dump(c, open(cache, "w"))
            self.parallel = c["parallel"]
            return
        self.cal = self.be.calibrate()
        self.always_think = self.be.needs_think() if self.cal else False
        w = self.be.wire({"reasoning": "ZZZQ", "content": "YYYQ"}) or ""
        self.reasoning = "ZZZQ" in w and "YYYQ" in w
        self.parallel = self.be.wire(two) is not None
        os.makedirs(os.path.dirname(cache), exist_ok=True)
        json.dump({"cal": self.cal, "always_think": self.always_think, "reasoning": self.reasoning, "parallel": self.parallel}, open(cache, "w"))

    def fit(self, action):
        a = dict(action)
        if not self.parallel and len(a.get("tool_calls") or []) > 1:
            a["tool_calls"] = a["tool_calls"][:1]      # the model's own template has no spelling for a turn with several calls
        if not self.reasoning:
            a.pop("reasoning", None)
        elif self.always_think and not a.get("reasoning"):
            a["reasoning"] = "t"
        return a

    def script(self, rules):
        self.h.post(self.base + "/puppet/script", json={"rules": rules, "default": self.fit(DEFAULT)})

    def reset(self):
        self.h.post(self.base + "/puppet/reset")


def parse_resp(h):
    return DL.response(DL.dialect_of(h["path"]) or "chat", h)


def canon_req(h):
    """The canonical (chat-style) view of a request in any dialect."""
    try:
        return DL.request(DL.dialect_of(h["path"]) or "chat", json.loads(h["req"]))
    except Exception:  # noqa
        return {"messages": None, "tools": None}


def agent_of(text):
    return "C" if M.C("sysC") in text else ("P" if M.C("sysP") in text else "?")


def conversation(fw, topo, scen_name, turns, P, Cb, stream, compact):
    sides = {P.name: P, Cb.name: Cb}
    for s in sides.values():
        s.reset()
    M.EXEC.clear()
    if fw.endswith("+gw"):          # the client talks to the gateway, which knows each backend by its name
        lead = (D.GATEWAY, P.name + ">" + Cb.name) if topo == "fallback" else (D.GATEWAY, P.name)     # "a>b": a with fallback b
        drv = D.make(fw, topo, lead, (D.GATEWAY, Cb.name), stream, compact)
    else:
        drv = D.make(fw, topo, (P.base, P.model), (Cb.base, Cb.model), stream, compact)
    rec_turns, marks = [], []
    nid = {"P": 0, "C": 0}

    def number(actions, who):
        """Call ids continue across the conversation, as a model that reads its own history numbers them."""
        out = []
        for a in actions:
            a = dict(a, id_base=nid[who])
            nid[who] += len(a.get("tool_calls") or [])
            out.append(a)
        return out
    final = getattr(drv, "final_call", None)
    alias = getattr(drv, "tool_alias", None) or {}          # name on the wire -> probe name (a framework may prefix tool names)
    wire = {v: k for k, v in alias.items()}
    unwrap = getattr(drv, "arg_unwrap", None)               # a framework may nest the arguments under one key

    def proto(actions):
        """Script the model in the framework's own protocol: its wire names for the probe tools, its argument nesting,
        and, where it defines how a model ends a turn (a `final_answer` tool call), final answers as that call."""
        out = []
        for a in actions:
            if final and (a.get("content") or "").strip() and not a.get("tool_calls") and "error_after" not in a and not a.get("truncate_frac"):
                a = {**a, "content": "", "tool_calls": [M.call(final[0], **{final[1]: a["content"]})]}
            if (wire or unwrap) and a.get("tool_calls"):
                a = {**a, "tool_calls": [{**t, "name": wire.get(t["name"], t["name"]),
                                          "arguments": ({unwrap: t["arguments"]} if unwrap and t["name"] in wire else t["arguments"])}
                                         for t in a["tool_calls"]]}
            out.append(a)
        return out
    for ti, t in enumerate(turns):
        t = dict(t, P=proto(t["P"]), C=proto(t["C"]))
        lead = Cb if (topo == "switch" and ti > 0) else P      # switch: the lead moves to Cb after the first user turn
        pa = number([lead.fit(a) for a in t["P"]], "P")
        ca = number([Cb.fit(a) for a in t["C"]], "C")
        if topo == "fallback":                                  # the lead's model is P with Cb as its fallback
            fa = [dict(Cb.fit(a), id_base=100 + i) for i, a in enumerate(t.get("F") or [])]
            P.script([{"match": M.C("sysP"), "actions": pa}])
            Cb.script([{"match": M.C("sysP"), "actions": fa}])
            pa = pa + fa                                        # what the lead's model is scripted to say, on either backend
        elif topo == "switch":
            side = lead                                             # Cb may be P itself: then this is a pure resume
            side.script([{"match": M.C("sysP"), "actions": pa}, {"match": None, "actions": [side.fit(SUMMARY)] * 6}])
        elif P.name == Cb.name:
            P.script([{"match": M.C("sysC"), "actions": ca}, {"match": M.C("sysP"), "actions": pa}, {"match": None, "actions": [P.fit(SUMMARY)] * 6}])
        else:
            P.script([{"match": M.C("sysP"), "actions": pa}, {"match": None, "actions": [P.fit(SUMMARY)] * 6}])
            Cb.script([{"match": M.C("sysC"), "actions": ca}])
        M.FAIL["on"] = t.get("tool_fail")
        marks.append({n: len(s.be.http()) for n, s in sides.items()})
        out = err = None

        def _alarm(*_):
            raise TimeoutError("user turn exceeded time limit")
        signal.signal(signal.SIGALRM, _alarm)
        signal.alarm(120)
        try:
            out = drv.turn(t["q"])
        except BaseException as e:  # noqa
            if isinstance(e, KeyboardInterrupt):
                raise
            err = f"{type(e).__name__}: {str(e)[:260]}".replace("\n", " ")
        finally:
            signal.alarm(0)
        rec_turns.append({"q": t["q"], "out": out if isinstance(out, str) or out is None else str(out), "err": err,
                          "fault": t.get("fault", ""), "tool_fail": t.get("tool_fail"), "script": {"P": pa, "C": ca}, "fins": t.get("fins")})
    # ---- collect: every model call and every rejected request, in time order, with its user turn
    calls, rejects = [], []
    for n, s in sides.items():
        http = [h for h in s.be.http() if DL.dialect_of(h["path"]) and not h.get("ref")]
        by_seq = {h["seq"]: h for h in http}
        traced = set()
        for tr in s.be.trace():
            if tr.get("ref"):
                continue
            h = by_seq.get(tr.get("http"))
            traced.add(tr.get("http"))
            req = canon_req(h) if h else {}
            turn = max([i for i, m in enumerate(marks) if h and h["seq"] >= m[n]] or [0])
            calls.append({"backend": n, "t": tr["t"], "agent": agent_of(tr["prompt_text"]), "turn": turn, "prompt_text": tr["prompt_text"],
                          "action": tr["action"], "emit_text": tr.get("emit_text") if tr["finish"].lower().endswith("stop") and "error_after" not in tr["action"] else None,
                          "emitted": tr.get("emitted_text") or "", "finish": tr["finish"],
                          "req": {"messages": req.get("messages"), "tools": req.get("tools")}, "resp": parse_resp(h) if h else None,
                          "dialect": DL.dialect_of(h["path"]) if h else None})
        for h in http:
            if h["seq"] in traced:
                continue
            if (h["status"] or 0) < 400:
                err = DL.stream_error(h["resp"] or "")          # refused before generation, reported inside the event stream
                if not err:
                    continue
                h = dict(h, status=500, resp="in-stream error: " + err)
            req = canon_req(h)
            turn = max([i for i, m in enumerate(marks) if h["seq"] >= m[n]] or [0])
            rejects.append({"backend": n, "seq": h["seq"], "turn": turn, "status": h["status"], "error": h["resp"][:300],
                            "agent": agent_of(json.dumps(req.get("messages") or "")), "req": {"messages": req.get("messages"), "tools": req.get("tools")},
                            "dialect": DL.dialect_of(h["path"])})
    calls.sort(key=lambda c: c["t"])
    for c in calls:                                         # the checker thinks in probe names and flat arguments
        for t in (c["action"].get("tool_calls") or []) if (alias or unwrap) else []:
            if t["name"] in alias:
                t["name"] = alias[t["name"]]
                if unwrap and isinstance(t.get("arguments"), dict) and unwrap in t["arguments"]:
                    t["arguments"] = t["arguments"][unwrap]
    rec = {"fw": fw, "topology": topo, "scenario": scen_name, "P": P.name, "C": Cb.name, "stream": stream, "compact": compact,
           "turns": rec_turns, "calls": calls, "rejects": rejects, "exec": list(M.EXEC)}
    return rec


def references(calls, sides, topo):
    """Template-relative reference for every model call: the prompt the SAME frontend renders for the faithful history.
    The faithful history is the client's own request with each earlier assistant turn replaced by what the model
    actually emitted there (content, reasoning under both field names, the same calls); everything the client
    contributes itself (system and user messages, tool results, call ids) is kept as the client sent it."""
    threads, child = {}, 0
    for c in calls:
        msgs = (c.get("req") or {}).get("messages") or []
        assist = [i for i, m in enumerate(msgs) if m.get("role") == "assistant" and
                  (m.get("tool_calls") or K.text_of(m.get("content")).strip() or K.msg_reasoning(m).strip())]
        if topo == "handoff":
            key = "conv"
        elif c["agent"] == "C":
            child += (len(assist) == 0)
            key = f"C{child}"
        else:
            key = c["agent"]
        log = threads.setdefault(key, [])
        c["thread"] = key
        c["ref_prompt"] = c["ref_status"] = None
        if assist and len(assist) == len(log) and msgs:
            faithful = [dict(m) for m in msgs]
            ok = True
            for i, a in zip(assist, log):
                m = msgs[i]
                am = {"role": "assistant", "content": a.get("content") or ""}
                if a.get("reasoning"):
                    am["reasoning"] = am["reasoning_content"] = a["reasoning"]
                ids = [t.get("id") for t in m.get("tool_calls") or []]
                if a.get("tool_calls"):
                    if len(ids) != len(a["tool_calls"]):
                        ok = False
                        break
                    am["tool_calls"] = [{"id": ids[j], "type": "function", "function": {"name": t["name"], "arguments": json.dumps(t["arguments"], ensure_ascii=False)}}
                                        for j, t in enumerate(a["tool_calls"])]
                elif ids:
                    ok = False
                    break
                faithful[i] = am
            if ok:
                s = sides[c["backend"]]
                body = {"model": s.model, "messages": faithful, "max_tokens": 1}
                if c["req"].get("tools"):
                    body["tools"] = c["req"]["tools"]
                r = s.h.post(s.base + "/v1/chat/completions", json=body, headers={"X-Puppet-Ref": "1"})
                c["ref_status"] = r.status_code
                if r.status_code == 200:
                    c["ref_prompt"] = [x for x in s.be.trace() if x.get("ref")][-1]["prompt_text"]
                else:
                    c["ref_error"] = r.text[:200]
        r_ = c.get("resp")
        if r_ is not None and r_.get("status") == 200 and not r_.get("error") and c["finish"].lower().endswith("stop") and (
                (c["action"].get("content") or "").strip() or c["action"].get("tool_calls") or (c["action"].get("reasoning") or "").strip()):
            log.append(c["action"])


def save_corpus(rec):
    os.makedirs(CORPUS, exist_ok=True)
    for kind, items in (("ok", rec["calls"]), ("rejected", rec["rejects"])):
        for c in items:
            m = (c.get("req") or {}).get("messages")
            if not m or len(m) < 3 or c.get("dialect") not in (None, "chat"):
                continue
            body = {"messages": m, "tools": c["req"].get("tools")}
            hid = hashlib.md5(json.dumps(body, sort_keys=True).encode()).hexdigest()[:16]
            p = f"{CORPUS}/{hid}.json"
            if not os.path.exists(p):
                json.dump({"from": {"fw": rec["fw"], "topology": rec["topology"], "scenario": rec["scenario"], "backend": c["backend"],
                                    "agent": c["agent"], "turn": c["turn"], "stream": rec["stream"], "source_outcome": kind}, **body},
                          open(p, "w"), ensure_ascii=False)


def lock(names):
    """A puppet holds one script at a time: serialise the use of each backend across processes."""
    import fcntl
    os.makedirs(B.RUN + "/locks", exist_ok=True)
    held = []
    for n in sorted(set(names)):
        f = open(f"{B.RUN}/locks/{n}.lock", "w")
        fcntl.flock(f, fcntl.LOCK_EX)
        held.append(f)
    return held


def one(fw, topo, pname, cname, stream, compact, only=None):
    held = lock([pname, cname])
    try:
        return _one(fw, topo, pname, cname, stream, compact, only)
    finally:
        for f_ in held:
            f_.close()


def _one(fw, topo, pname, cname, stream, compact, only=None):
    P = Side(pname)
    Cb = P if cname == pname else Side(cname)
    os.makedirs(OUT, exist_ok=True)
    fn = f"{OUT}/{fw}__{topo}__{pname}__{cname}__{'s' if stream else 'n'}{'c' if compact else ''}.jsonl"
    f = open(fn, "w")
    if not P.cal or not Cb.cal:
        f.write(json.dumps({"skipped": "backend not calibrated", "P": pname, "C": cname}) + "\n")
        return
    probe = D.make(fw, topo, (P.base, P.model), (Cb.base, Cb.model), stream, compact)
    scen = SC.build(topo, probe.deleg, P.reasoning, Cb.reasoning)
    t0, n, nv = time.time(), 0, 0
    for name, turns in scen.items():
        if only and name not in only:
            continue
        if topo in ("single", "switch") and (name.startswith(("delegate", "helper", "handoff"))):
            continue
        if topo == "fallback" and pname == cname:
            continue
        if topo == "switch" and len(turns) < 2:
            continue
        try:
            rec = conversation(fw, topo, name, turns, P, Cb, stream, compact)
            if any(r["status"] == 500 and '"message":""' in r["error"].replace(" ", "") for r in rec["rejects"]):
                raise RuntimeError("the puppet could not spell a scripted action in this format (engine error without a message)")
            V = K.check(rec)
            save_corpus(rec)
        except Exception as e:  # noqa
            f.write(json.dumps({"fw": fw, "topology": topo, "scenario": name, "P": pname, "C": cname, "stream": stream,
                                "harness_error": f"{type(e).__name__}: {str(e)[:300]}"}) + "\n")
            continue
        slim = {k: rec[k] for k in ("fw", "topology", "scenario", "P", "C", "stream", "compact", "exec")}
        slim["turns"] = [{k: t[k] for k in ("q", "out", "err", "fault")} for t in rec["turns"]]
        slim["calls"] = [{"backend": c["backend"], "agent": c["agent"], "turn": c["turn"], "finish": c["finish"], "emit": (c["emitted"] or "")[:160],
                          "status": (c["resp"] or {}).get("status"), "n_msgs": len((c["req"] or {}).get("messages") or []), "dialect": c.get("dialect")}
                         for c in rec["calls"]]
        slim["n_rejects"] = len(rec["rejects"])
        slim["violations"] = V
        f.write(json.dumps(slim, ensure_ascii=False) + "\n")
        f.flush()
        n += 1
        nv += len(V)
    print(f"[{fw} {topo} {pname}->{cname} {'stream' if stream else 'nonstream'}] {n} conversations, {nv} violations, {time.time() - t0:.0f}s", flush=True)


def available():
    """Clients that can run in this interpreter, with their dialect variants ("name@dialect")."""
    mods = {"agents": "agents", "langgraph": "langchain.agents", "pydanticai": "pydantic_ai", "autogen": "autogen_agentchat",
            "llamaindex": "llama_index.core", "echo": "httpx"}
    extra = {("langgraph", "anthropic"): "langchain_anthropic", ("pydanticai", "anthropic"): "anthropic", ("autogen", "anthropic"): "anthropic",
             ("llamaindex", "responses"): "llama_index.llms.openai"}
    mods.update(D.EXTRA)
    out = []
    for fw, mod in mods.items():
        try:
            __import__(mod)
            if fw in D.EXTRA and not os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), f"drv_{fw}.py")):
                continue
        except Exception:  # noqa
            continue
        if fw == "echo" and "agents" not in sys.modules and not os.environ.get("ECHO"):
            pass
        out.append(fw)
        for d in D.DIALECTS.get(fw, ()):
            try:
                __import__(extra.get((fw, d), mod))
                out.append(fw + "@" + d)
            except Exception:  # noqa
                pass
        if fw == "echo":
            out += ["echo+gw", "echo@responses+gw", "echo@anthropic+gw"]
    return out


def plan(fws, up, opt):
    """The experiment matrix.  Cross-backend partners: for each lead three other backends (a ring with strides 1, 4, 7),
    so every backend is also a helper / a switch target for three leads with different formats."""
    ring = lambda p: [up[(up.index(p) + d) % len(up)] for d in (1, 4, 7) if len(up) > d]
    jobs = []
    for fw in fws:
        base, dialect = D.split(fw)
        for topo in D.topologies(fw):
            if dialect != "chat" and topo == "handoff":
                continue                # the dialect runs cover single, tool and switch
            for p in up:
                partners = [p] if topo == "single" else (ring(p) if topo == "fallback" else [p] + ring(p))   # switch to itself = resume
                for c in partners:
                    for stream in (False, True):
                        jobs.append([fw, topo, p, c, stream, False])
        if fw in D.COMPACT:             # history bounding: chat dialect only
            for p in up:
                for stream in (False, True):
                    jobs.append([fw, "single", p, p, stream, True])
    return jobs


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    opt = {a.split("=")[0]: (a.split("=")[1] if "=" in a else True) for a in sys.argv[1:] if a.startswith("--")}
    if args[0] == "one":
        one(args[1], args[2], args[3], args[4], "--stream" in opt, "--compact" in opt, set(opt["--only"].split(",")) if "--only" in opt else None)
    elif args[0] == "batch":                    # a long-lived worker: frameworks are imported once
        for fw, topo, p, c, stream, compact in json.load(open(args[1])):
            try:
                one(fw, topo, p, c, stream, compact)
            except Exception as e:  # noqa
                print(f"[{fw} {topo} {p}->{c}] worker error {type(e).__name__}: {str(e)[:200]}", flush=True)
    else:
        import random
        fws = opt["--fw"].split(",") if "--fw" in opt else available()
        up = [n for n in B.ZOO if B.alive(n)]
        if "--be" in opt:                       # restrict to these backends (frameworks run on the core set)
            up = [n for n in up if n in opt["--be"].split(",")]
        jobs = plan(fws, up, opt)
        if "--topo" in opt:                     # only these topologies
            jobs = [j for j in jobs if j[1] in opt["--topo"].split(",")]
        random.Random(7).shuffle(jobs)
        par = int(opt.get("--par", 6))
        print(len(jobs), "jobs,", par, "workers", flush=True)
        os.makedirs(OUT, exist_ok=True)
        procs = []
        for w in range(par):
            fn = f"{OUT}/.jobs_{os.getpid()}_{w}.json"
            json.dump(jobs[w::par], open(fn, "w"))
            procs.append(subprocess.Popen([sys.executable, "-m", "conv.run", "batch", fn], cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                          stderr=subprocess.DEVNULL))
        for p_ in procs:
            p_.wait()
        print("MATRIXDONE", flush=True)
