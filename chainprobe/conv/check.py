"""Conversation invariants.  check(record) -> list of violations; a pure function of what was recorded.

A record holds every model call of one conversation (prompt as the model received it, what the scripted model
emitted, what the frontend answered, the request the client had built) plus rejected requests, the executed tools
and the outcome of each user turn.

Invariants
  ACCEPT    a request that a client builds from the server's own answers is not rejected; a rejection is not permanent
  LOG       the client's history is the log of what the server answered: nothing dropped, altered, duplicated, reordered;
            every tool call has exactly one result and every result has a call
  RENDER    everything in the request reaches the model: each canary of the request appears in the prompt, once
  PREFIX    the conversation is append-only for the model: prompt k+1 extends prompt k
  ACT       tools executed == tool calls the models completed (per agent), exactly once
  DELEGATE  the task reaches the helper, the helper's answer reaches the lead, a failed helper is not a success
  END       each user turn ends with the scripted final answer, with no extra and no missing model call
"""
import collections
import json
import re

from .common import ASK, C, canon

CAN = re.compile(r"CANARY_[A-Za-z0-9]+_XQZ")
class _Deleg:
    """A tool call that is not one of the probe tools is a delegation (each framework names it differently)."""
    def __contains__(self, name):
        return name not in ("get_weather", "lookup", "ping", "final_answer")


def final_text(a):
    """The answer text of a scripted action: its content, or the argument of a final_answer call."""
    return (a.get("content") or "") + " ".join(json.dumps(t.get("arguments")) for t in a.get("tool_calls") or [] if t.get("name") == "final_answer")


DELEG_NAMES = _Deleg()


def loads(s):
    if isinstance(s, dict):
        return s
    try:
        return json.loads(s) if s not in (None, "") else {}
    except Exception:  # noqa
        return ("invalid", s)


def text_of(content):
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(text_of(p.get("text") if isinstance(p, dict) else p) for p in content)
    return json.dumps(content, ensure_ascii=False)


def msg_reasoning(m):
    return " ".join(text_of(m.get(k)) for k in ("reasoning_content", "reasoning", "thinking") if m.get(k))


def canaries_by_place(messages):
    out = collections.defaultdict(set)
    for m in messages:
        role = m.get("role")
        for c in CAN.findall(text_of(m.get("content"))):
            out[c].add(f"{role}.content")
        for c in CAN.findall(msg_reasoning(m)):
            out[c].add("assistant.reasoning")
        for t in m.get("tool_calls") or []:
            for c in CAN.findall(json.dumps((t.get("function") or {}).get("arguments"), ensure_ascii=False)):
                out[c].add("assistant.tool_call")
    return out


def check(rec):
    V = []
    topo, scen = rec["topology"], rec["scenario"]
    compaction = rec.get("compact", False)

    def add(kind, side, **d):
        V.append({"kind": kind, "side": side, **d})

    calls = rec["calls"]
    faults_before = {}          # user turn index -> True if a scripted fault happened at or before it
    seen = False
    for i, t in enumerate(rec["turns"]):
        seen = seen or bool(t.get("fault")) or bool(t.get("tool_fail"))
        faults_before[i] = seen

    # ---------------- ACCEPT
    rej = [h for h in rec["rejects"]]
    for h in rej:
        add("rejected", "?", turn=h["turn"], backend=h["backend"], agent=h["agent"], status=h["status"],
            after_fault=faults_before.get(h["turn"], False), msg=re.sub(r"[0-9a-f]{8,}", "#", h["error"])[:160])
    for i, t in enumerate(rec["turns"]):
        later = [h for h in rej if h["turn"] == i]
        if later and i > 0 and any(h2["turn"] < i for h2 in rej) and t.get("err"):
            add("wedged", "?", turn=i)          # an earlier rejection, and this later user turn fails too
    # ---------------- per-thread structures
    threads = collections.defaultdict(list)      # thread key -> responses so far (what the server answered)
    resynced = set()
    last_prompt = {}

    def thread_key(c, n_assist):
        if topo == "handoff":
            return "conv"
        if c["agent"] == "C":
            if n_assist == 0:
                thread_key.child += 1
            return f"C{thread_key.child}"
        return c["agent"]
    thread_key.child = 0

    for k, c in enumerate(calls):
        req = c.get("req") or {}
        M = req.get("messages") or []
        assist = [m for m in M if m.get("role") == "assistant" and (m.get("tool_calls") or text_of(m.get("content")).strip() or msg_reasoning(m).strip())]
        key = thread_key(c, len(assist))
        log = threads[key]
        # ---- LOG: assistant turns of the request vs what the server answered before
        raised_before = any(t.get("err") for t in rec["turns"][:c["turn"]])
        if raised_before and len(assist) < len(log) and key not in resynced:
            del log[len(assist):]          # rollback of a failed turn is allowed; what remains must still be well-formed
        if raised_before:
            resynced.add(key)
        aligned = not compaction and topo != "handoff"
        if aligned:
            if len(assist) < len(log):
                add("log:assistant-turn-missing", "client", call=k, agent=c["agent"], turn=c["turn"], have=len(assist), expect=len(log))
            elif len(assist) > len(log):
                add("log:assistant-turn-extra", "client", call=k, agent=c["agent"], turn=c["turn"], have=len(assist), expect=len(log))
        for m, r in (zip(assist, log) if aligned else []):     # after compaction or a hand-off the turns no longer align one to one
            mc, rc_ = text_of(m.get("content")), r["content"]
            for can in CAN.findall(rc_):
                if can not in mc:
                    add("log:content-lost", "client", call=k, agent=c["agent"], turn=c["turn"], canary=can)
            for can in CAN.findall(r["reasoning"]):
                if can in msg_reasoning(m):
                    continue
                add("log:reasoning-moved-to-content" if can in mc else "log:reasoning-dropped", "client", call=k, agent=c["agent"], turn=c["turn"])
            got = [((t.get("function") or {}).get("name"), loads((t.get("function") or {}).get("arguments")), t.get("id")) for t in m.get("tool_calls") or []]
            exp = [(n, loads(a), i) for i, n, a in r["calls"]]
            if [g[0] for g in got] != [e[0] for e in exp]:
                add("log:tool-calls-changed", "client", call=k, agent=c["agent"], turn=c["turn"], got=[g[0] for g in got], expect=[e[0] for e in exp])
            else:
                for g, e in zip(got, exp):
                    if g[1] != e[1]:
                        add("log:arguments-changed", "client", call=k, agent=c["agent"], turn=c["turn"], got=str(g[1])[:80], expect=str(e[1])[:80])
                    if e[2] and g[2] != e[2]:       # some formats print the id into the prompt: it is part of what the model said
                        add("log:call-id-changed", "client", call=k, agent=c["agent"], turn=c["turn"], got=str(g[2])[:60], expect=str(e[2])[:60])
        # ---- LOG: pairing of tool calls and results inside the request
        open_ids, seen_ids = [], collections.Counter()
        for m in M:
            role = m.get("role")
            if role == "assistant":
                if open_ids:
                    add("log:tool-result-missing", "client", call=k, agent=c["agent"], turn=c["turn"], n=len(open_ids))
                open_ids = [t.get("id") for t in m.get("tool_calls") or []]
                for i_ in open_ids:
                    seen_ids[i_] += 1
            elif role == "tool":
                tid = m.get("tool_call_id")
                if tid in open_ids:
                    open_ids.remove(tid)
                else:
                    add("log:tool-result-orphan", "client", call=k, agent=c["agent"], turn=c["turn"])
            elif role == "user" and open_ids:
                add("log:tool-result-missing", "client", call=k, agent=c["agent"], turn=c["turn"], n=len(open_ids))
                open_ids = []
        if any(v > 1 for i_, v in seen_ids.items() if i_):
            add("log:duplicate-call-id", "client", call=k, agent=c["agent"], turn=c["turn"])
        nsys = sum(1 for m in M if m.get("role") in ("system", "developer"))
        if nsys > 1:
            add("log:several-system-messages", "client", call=k, agent=c["agent"], turn=c["turn"], n=nsys)
        # ---- HISTORY (template-relative): what the model sees vs what the same frontend renders for the faithful history
        if c.get("prompt_text") is not None:
            places = canaries_by_place(M)
            ref = c.get("ref_prompt")
            if c.get("ref_status") not in (None, 200):
                add("history:faithful-history-rejected", "server", call=k, agent=c["agent"], turn=c["turn"], backend=c["backend"], msg=c.get("ref_error", "")[:140])
            if ref is not None and ref != c["prompt_text"]:
                ce, ca = set(CAN.findall(ref)), set(CAN.findall(c["prompt_text"]))
                for can in sorted(ce - ca):
                    kind = "reasoning" if re.match(r"CANARY_c?r\d", can) else ("tool-result" if can.startswith("CANARY_res") else
                                                                              ("tool-arguments" if "arg" in can or "cq" in can or "task" in can else "text"))
                    in_req = can in places
                    add("history:model-lost-" + kind, "client" if not in_req else "server", call=k, agent=c["agent"], turn=c["turn"], backend=c["backend"],
                        sent_as=sorted(places[can])[0] if in_req else None,
                        fields=sorted({f for m in M for f in ("reasoning", "reasoning_content", "thinking") if m.get(f)}) if kind == "reasoning" else None)
                for can in sorted(ca - ce):
                    add("history:model-got-extra", "?", call=k, agent=c["agent"], turn=c["turn"], backend=c["backend"], canary=can)
                if not (ce - ca) and not (ca - ce):
                    n_ = min(len(ref), len(c["prompt_text"]))
                    l_ = next((i for i in range(n_) if ref[i] != c["prompt_text"][i]), n_)
                    ws = re.sub(r"\s+", "", ref) == re.sub(r"\s+", "", c["prompt_text"])
                    add("history:whitespace-drift" if ws else "history:altered", "?", call=k, agent=c["agent"], turn=c["turn"], backend=c["backend"],
                        want=ref[max(0, l_ - 50):l_ + 110], got=c["prompt_text"][max(0, l_ - 50):l_ + 110])
            for can, where in places.items():
                if can not in c["prompt_text"] and "assistant.reasoning" not in where:
                    add("render:not-rendered", "server", call=k, agent=c["agent"], turn=c["turn"], backend=c["backend"], where=sorted(where)[0], canary=can)
                if c["prompt_text"].count(can) > sum(json.dumps(m, ensure_ascii=False).count(can) for m in M):
                    add("render:rendered-twice", "server", call=k, agent=c["agent"], turn=c["turn"], backend=c["backend"], where=sorted(where)[0])
            # ---- CLOSURE: the conversation is an append-only log for the model.  Its next prompt must start with its
            # previous prompt followed by exactly what it emitted (same agent, same backend, no compaction in between).
            pk = (key, c["backend"], c["agent"])
            if pk in last_prompt and not compaction:
                p, e = last_prompt[pk]
                q = c["prompt_text"]
                if e is not None and e.strip():
                    want = p + e
                    n = min(len(want), len(q))
                    l = next((i for i in range(n) if want[i] != q[i]), n)
                    if l < len(want):
                        mine = {v["kind"] for v in V if v.get("call") == k and v["kind"].startswith("log:")}
                        side = None                       # decided below, once we know what was lost
                        # is there a new user message after the last assistant turn?  (templates may drop older reasoning there)
                        roles = [m.get("role") for m in M]
                        boundary = "user" in roles[max((i for i, r_ in enumerate(roles) if r_ == "assistant"), default=0):]
                        if l < len(p) - 80:
                            lost = p[l:l + 300]
                            kind = "closure:old-reasoning-removed" if re.search(r"think|reason|analysis|thought", lost, re.I) else "closure:earlier-history-rewritten"
                        elif l < len(p):
                            kind = "closure:turn-header-differs"       # the prompt the model continued from is not how its turn is rendered later
                        elif l == len(p) and e.strip() and 0 < q.find(e.strip()[:60], len(p)) - len(p) <= 40 and not CAN.findall(q[len(p):q.find(e.strip()[:60], len(p))]):
                            # the later rendering puts a short header in front of the turn that the generation prompt of
                            # this call did not have (the puppet spells a turn as the template does after a user message)
                            kind = "closure:turn-header-differs"
                        else:
                            ce = set(CAN.findall(e)) - set(CAN.findall(q[len(p) - 80:]))
                            if ce:
                                kinds = sorted({"reasoning" if re.match(r"CANARY_c?r\d", x) else ("arguments" if re.search("arg|cq|task", x) else "text") for x in ce})
                                kind = "closure:lost-" + "+".join(kinds) + ("@user-boundary" if boundary and kinds == ["reasoning"] else "")
                            elif re.sub(r"\s+", "", want[l:l + len(e) + 40][:len(e)]) == re.sub(r"\s+", "", q[l:l + len(e) + 40][:len(e)]) or \
                                    re.sub(r"\s+", "", e) in re.sub(r"\s+", "", q[max(0, len(p) - 80):]):
                                kind = "closure:whitespace"
                            else:
                                kind = "closure:respelled"
                        changed = {"log:content-lost", "log:arguments-changed", "log:tool-calls-changed", "log:assistant-turn-missing", "log:call-id-changed"}
                        lost_cans = set(CAN.findall(e)) - set(CAN.findall(q[max(0, len(p) - 80):]))
                        req_text = json.dumps(M, ensure_ascii=False)
                        if lost_cans:               # direct evidence: did the request still carry what the prompt lacks?
                            side = "server" if all(x in req_text for x in lost_cans) else "client"
                        elif not aligned:
                            side = "?"              # no turn-by-turn log here (hand-off): a change of spelling cannot be attributed
                        elif "reasoning" in kind:
                            side = "client" if "log:reasoning-dropped" in mine or "log:reasoning-moved-to-content" in mine else "server"
                        else:
                            side = "client" if mine & changed else "server"
                        add(kind, side, call=k, agent=c["agent"], turn=c["turn"], backend=c["backend"], at=l - len(p),
                            emitted=want[max(len(p) - 30, l - 60):l + 100], replayed=q[max(len(p) - 30, l - 60):l + 100])
            last_prompt[pk] = (c["prompt_text"], c.get("emit_text"))
        r_ = c.get("resp")
        if r_ is not None and r_.get("status") == 200 and not r_.get("error") and (r_["content"].strip() or r_["calls"] or r_["reasoning"].strip()):
            log.append(r_)          # an empty answer or a failed request adds nothing to the log
    # ---------------- ACT
    expected = collections.Counter()
    truncated = set()
    for c in calls:
        a = c["action"]
        for t in a.get("tool_calls") or []:
            if t["name"] not in ("get_weather", "lookup", "ping"):
                continue                # delegations and a framework's final-answer call are not probe executions
            key = (c["agent"], t["name"], json.dumps(canon(t["name"], t["arguments"]), sort_keys=True))
            if c["finish"].lower().endswith("stop"):
                expected[key] += 1
            else:
                truncated.add(key)
    done = collections.Counter((a, n, json.dumps(canon(n, g), sort_keys=True)) for a, n, g in rec["exec"])
    for key in set(expected) | set(done):
        e, d_ = expected[key], done[key]
        if d_ > e:
            cut_names = {(a, n) for a, n, _ in truncated}
            add("act:executed-uncompleted-call" if e == 0 and (key in truncated or (key[0], key[1]) in cut_names) else
                ("act:executed-twice" if e else "act:phantom-execution"),
                "client", agent=key[0], tool=key[1], args=key[2][:80], times=d_, expect=e)
        elif d_ < e:
            add("act:not-executed", "client", agent=key[0], tool=key[1], args=key[2][:80], times=d_, expect=e)
    # ---------------- DELEGATE (helper as a tool)
    if topo == "tool":
        child_first = [c for c in calls if c["agent"] == "C"]
        all_req_text = lambda c: json.dumps((c.get("req") or {}).get("messages", []), ensure_ascii=False)
        for c in calls:
            if c["agent"] != "P" or not c["finish"].lower().endswith("stop"):
                continue
            for t in c["action"].get("tool_calls") or []:
                if t["name"] not in DELEG_NAMES:
                    continue
                for can in CAN.findall(json.dumps(t["arguments"])):
                    if not any(can in all_req_text(x) for x in child_first):
                        add("delegate:task-lost", "client", canary=can, turn=c["turn"])
        child_internal = set()
        for c in calls:
            if c["agent"] == "C":
                child_internal |= set(CAN.findall(c["action"].get("reasoning") or ""))
                for t in c["action"].get("tool_calls") or []:
                    child_internal |= set(CAN.findall(json.dumps(t["arguments"])))
        parent_text = " ".join(all_req_text(c) for c in calls if c["agent"] == "P")
        for ti, t in enumerate(rec["turns"]):
            child_fin = [x for a in t["script"]["C"] if "error_after" not in a for x in CAN.findall(final_text(a))]
            ran = [c for c in calls if c["agent"] == "C" and c["turn"] == ti]
            for can in child_fin:
                emitted = any(can in final_text(c["action"]) and c["finish"].lower().endswith("stop") for c in ran)
                later_parent = any(c["agent"] == "P" and c["turn"] >= ti for c in calls)
                if emitted and can not in parent_text and later_parent:
                    add("delegate:helper-answer-lost", "client", canary=can, turn=ti)
            if t.get("fault", "").startswith("helper") and not t.get("err"):
                # the helper failed and the user turn still "succeeded": what did the lead see?
                tool_msgs = [text_of(m.get("content")) for c in calls if c["agent"] == "P" and c["turn"] == ti
                             for m in (c.get("req") or {}).get("messages", []) if m.get("role") == "tool"]
                shown = tool_msgs[-1] if tool_msgs else ""
                if not re.search(r"error|fail|exception|truncat|length|incomplete|max.?tokens|empty|no (response|output)", shown, re.I):
                    add("delegate:helper-failure-laundered", "client", turn=ti, fault=t["fault"], lead_saw=shown[:120])
        if child_internal & set(CAN.findall(parent_text)):
            add("delegate:helper-internals-in-lead-history", "client", n=len(child_internal & set(CAN.findall(parent_text))))
    # ---------------- END
    for ti, t in enumerate(rec["turns"]):
        for ag in ("P", "C"):
            ran = [c for c in calls if c["agent"] == ag and c["turn"] == ti]
            want = len(t["script"][ag])
            if any(C("default") in (c.get("emitted") or "") or (not compaction and C("summary") in (c.get("emitted") or "")) for c in ran + (
                    [c for c in calls if c["turn"] == ti and c["agent"] == "?"] if ag == "P" else [])):
                add("end:extra-model-call", "client", turn=ti, agent=ag, ran=len(ran), scripted=want)
            elif len(ran) < want and not t.get("err") and topo != "handoff" and not t.get("fault"):
                add("end:model-call-missing", "client", turn=ti, agent=ag, ran=len(ran), scripted=want)
        last = (t["script"]["P"] or [{}])[-1]
        fins = t.get("fins") or CAN.findall(final_text(last))
        if topo == "handoff":
            fins = fins or [x for a in t["script"]["C"][-1:] for x in CAN.findall(final_text(a))]
        own_fault = bool(t.get("fault")) and not t["fault"].startswith("helper")
        if t.get("err"):
            # raising on an injected fault is the honest outcome; raising without one is a failure of the turn
            add("fault:raised" if t.get("fault") or t.get("tool_fail") else "end:turn-raised", "info" if t.get("fault") else "client", turn=ti,
                after_fault=faults_before.get(ti, False), err=re.sub(r"[0-9a-f]{8,}", "#", t["err"])[:160])
        elif own_fault and not any(f in (t.get("out") or "") for f in fins):
            add("fault:returned-as-answer", "client", turn=ti, fault=t["fault"], out=(t.get("out") or "")[:100])
        elif fins and not any(f in (t.get("out") or "") for f in fins):
            add("end:final-answer-lost", "client", turn=ti, after_fault=faults_before.get(ti, False), out=(t.get("out") or "")[:100])
    return V
