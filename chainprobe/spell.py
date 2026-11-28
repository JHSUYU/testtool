"""Request-side metamorphic testing: one conversation, many legal spellings.

Study finding F2: the largest interaction boundary is "the history a client sends back to the
frontend".  The Chat Completions schema lets a client spell the same conversation in many ways
(content as string / parts / null, arguments compact / pretty / dict, id formats, null fields left
by model_dump, reasoning vs reasoning_content, developer vs system ...) and each chat template was
written against one spelling.  Relation checked here:

    render(spelling_i(H)) == render(baseline(H))        for every spec-equivalent spelling

Baseline = the history a faithful client holds after talking to THIS frontend (so the baseline is
produced by the system under test itself).  The check needs no model behaviour at all: every
finding is deterministic and reproducible with one curl.

  python spell.py [backends...]        -> /bulk/agent-serving/cp/spell.json
Verdicts: ok | drift (whitespace) | REJECT (4xx) | CRASH (5xx) | LOSS (canary gone) |
          ARTIFACT (python/None/JSON-part repr in the prompt) | DIFF (other model-visible change)
"""
import copy
import json
import re
import sys

import backends as B
import core
import drivers as D

CAN = core.CAN
ARTIFACT = re.compile(r"\bNone\b|\[\{'type'|\{'type': 'text'|\{\"type\": ?\"text\"|\{'city'|\{'query'|<class '|Undefined|\{'text':")


# ------------------------------------------------------------------ baselines
def baseline(be, step):
    """Messages a faithful hand-written client holds after the model did `step` (2nd request of the raw loop)."""
    run = D.make("raw", be.base, be.model)
    be.reset([step["action"], core.FINAL])
    D.EXEC.clear()
    try:
        run("Q " + D.C("user"))
    except Exception:  # noqa
        return None
    bodies = [json.loads(h["req"]) for h in be.http() if h["path"].endswith("/chat/completions") and not h["ref"]]
    if len(bodies) < 2:
        return None
    m = bodies[1]["messages"]
    return {"call": m,
            "full": m + [{"role": "assistant", "content": "final " + D.C("final")}, {"role": "user", "content": "next " + D.C("user2")}]}


def render(be, messages, path="/v1/chat/completions", body=None):
    be.h.post(be.base + "/puppet/reset")
    body = body or {"model": be.model, "messages": messages, "tools": D.TOOLS, "max_tokens": 1}
    r = be.h.post(be.base + path, headers={"X-Puppet-Ref": "1"}, json=body)
    if r.status_code != 200:
        try:
            e = r.json()
            msg = (e.get("error") or {}).get("message") or e.get("message") or r.text
        except Exception:  # noqa
            msg = r.text
        return r.status_code, str(msg)[:260]
    tr = be.trace()
    return (200, tr[-1]["prompt_text"]) if tr else (200, "")


# ------------------------------------------------------------------ spelling operators
def _each(msgs, role, f):
    out, hit = copy.deepcopy(msgs), False
    for m in out:
        if m.get("role") == role and f(m) is not False:
            hit = True
    return out if hit else None


def _parts(role):
    def op(msgs):
        def f(m):
            if not isinstance(m.get("content"), str) or not m["content"]:
                return False
            m["content"] = [{"type": "text", "text": m["content"]}]
        return _each(msgs, role, f)
    return op


def _split_user(msgs):
    def f(m):
        c = m.get("content")
        if not isinstance(c, str) or len(c) < 4:
            return False
        h = c.index(" ") + 1 if " " in c else len(c) // 2
        m["content"] = [{"type": "text", "text": c[:h]}, {"type": "text", "text": c[h:]}]
    return _each(msgs, "user", f)


def _asst_content(val):
    def op(msgs):
        def f(m):
            if not m.get("tool_calls") or m.get("content"):
                return False
            if val == "omit":
                if "content" not in m:
                    return False
                del m["content"]
            else:
                if "content" in m and m["content"] == val:
                    return False
                m["content"] = val
        return _each(msgs, "assistant", f)
    return op


def _null_fields(msgs):
    def f(m):
        for k in ("refusal", "audio", "function_call", "annotations"):
            m.setdefault(k, None)
        for k in ("reasoning", "reasoning_content"):
            m.setdefault(k, None)
        if not m.get("tool_calls"):
            m["tool_calls"] = None
    return _each(msgs, "assistant", f)


def _final_tc(val):
    def op(msgs):
        def f(m):
            if m.get("tool_calls"):
                return False
            m["tool_calls"] = copy.deepcopy(val)
        return _each(msgs, "assistant", f)
    return op


def _args(fn):
    def op(msgs):
        def f(m):
            hit = False
            for tc in m.get("tool_calls") or []:
                new = fn(tc["function"]["arguments"])
                if new is not None and new != tc["function"]["arguments"]:
                    tc["function"]["arguments"] = new
                    hit = True
            return hit
        return _each(msgs, "assistant", f)
    return op


def _reid(style):
    def op(msgs):
        out = copy.deepcopy(msgs)
        mp, n = {}, 0
        for m in out:
            for tc in m.get("tool_calls") or []:
                new = style(n, tc["function"]["name"])
                mp[tc["id"]] = new
                tc["id"] = new
                n += 1
        for m in out:
            if m.get("role") == "tool" and m.get("tool_call_id") in mp:
                m["tool_call_id"] = mp[m["tool_call_id"]]
        return out if mp else None
    return op


def _tc_field(fn):
    def op(msgs):
        def f(m):
            if not m.get("tool_calls"):
                return False
            for i, tc in enumerate(m["tool_calls"]):
                fn(i, tc)
        return _each(msgs, "assistant", f)
    return op


def _tool_name(msgs):
    out = copy.deepcopy(msgs)
    names = {tc["id"]: tc["function"]["name"] for m in out for tc in m.get("tool_calls") or []}
    hit = False
    for m in out:
        if m.get("role") == "tool" and "name" not in m and m.get("tool_call_id") in names:
            m["name"] = names[m["tool_call_id"]]
            hit = True
    return out if hit else None


def _reasoning(mode):
    def op(msgs):
        def f(m):
            r = m.get("reasoning") or m.get("reasoning_content")
            if mode == "empty":
                if r:
                    return False
                m["reasoning"] = ""
                return None
            if not r:
                return False
            m.pop("reasoning", None)
            m.pop("reasoning_content", None)
            if mode == "reasoning_content":
                m["reasoning_content"] = r
            elif mode == "reasoning":
                m["reasoning"] = r
            elif mode == "both":
                m["reasoning"] = m["reasoning_content"] = r
        return _each(msgs, "assistant", f)
    return op


def _developer(msgs):
    def f(m):
        m["role"] = "developer"
    return _each(msgs, "system", f)


def _system_two(msgs):
    out = copy.deepcopy(msgs)
    for i, m in enumerate(out):
        if m.get("role") == "system" and isinstance(m.get("content"), str) and " " in m["content"]:
            a, b = m["content"].rsplit(" ", 1)
            out[i:i + 1] = [{"role": "system", "content": a}, {"role": "system", "content": b}]
            return out
    return None


def _user_two(msgs):
    out = copy.deepcopy(msgs)
    for i, m in enumerate(out):
        if m.get("role") == "user" and isinstance(m.get("content"), str) and " " in m["content"]:
            a, b = m["content"].split(" ", 1)
            out[i:i + 1] = [{"role": "user", "content": a}, {"role": "user", "content": b}]
            return out
    return None


def _tool_reorder(msgs):
    out = copy.deepcopy(msgs)
    idx = [i for i, m in enumerate(out) if m.get("role") == "tool"]
    if len(idx) < 2 or idx[1] != idx[0] + 1:
        return None
    out[idx[0]], out[idx[1]] = out[idx[1]], out[idx[0]]
    return out


def _asst_split(msgs):
    out = copy.deepcopy(msgs)
    for i, m in enumerate(out):
        if m.get("role") == "assistant" and m.get("tool_calls") and isinstance(m.get("content"), str) and m["content"].strip():
            a = {k: v for k, v in m.items() if k != "tool_calls"}
            b = {"role": "assistant", "content": "", "tool_calls": m["tool_calls"]}
            out[i:i + 1] = [a, b]
            return out
    return None


def _orphan(msgs):
    out = [copy.deepcopy(m) for m in msgs if not (m.get("role") == "assistant" and m.get("tool_calls"))]
    return out if len(out) != len(msgs) else None


def _missing_result(msgs):
    if not any(m.get("role") == "tool" for m in msgs):
        return None
    out = [copy.deepcopy(m) for m in msgs if m.get("role") != "tool"]
    if out[-1].get("role") == "assistant":
        out.append({"role": "user", "content": "continue " + D.C("user3")})
    return out


def _empty_asst(msgs):
    """A turn that produced nothing (think-only / empty output) replayed as an empty assistant message + nudge."""
    return copy.deepcopy(msgs) + [{"role": "assistant", "content": ""}, {"role": "user", "content": "go on " + D.C("user3")}]


def _trailing_ws(msgs):
    def f(m):
        if not isinstance(m.get("content"), str) or not m["content"]:
            return False
        m["content"] = m["content"] + "\n"
    return _each(msgs, "tool", f)


def _pretty(a):
    try:
        return json.dumps(json.loads(a), indent=2, ensure_ascii=False)
    except Exception:  # noqa
        return None


def _asdict(a):
    try:
        return json.loads(a)
    except Exception:  # noqa
        return None


def _escaped(a):
    try:
        return json.dumps(json.loads(a), ensure_ascii=True)
    except Exception:  # noqa
        return None


def _zero(v):
    return lambda a: v if a.strip() in ("{}", "") else None


import hashlib


def _h(i, n=24):
    return hashlib.md5(str(i).encode()).hexdigest()[:n]


# name: (operator, expectation, real-world source)
#   EQ      spec-equivalent: prompt must be identical
#   VALID   legal request: must be accepted, no canary lost, no artifact
#   INVALID structurally broken history: silent acceptance with loss is reported
OPS = {
    "user-parts":        (_parts("user"), "EQ", "content as [{type:text}] (Vercel AI SDK, LangChain blocks, Agents SDK)"),
    "system-parts":      (_parts("system"), "EQ", "same, system"),
    "tool-parts":        (_parts("tool"), "EQ", "same, tool result"),
    "asst-parts":        (_parts("assistant"), "EQ", "same, assistant"),
    "user-split-parts":  (_split_user, "VALID", "two text parts in one user message"),
    "asst-content-null": (_asst_content(None), "EQ", "OpenAI's own response shape; model_dump()"),
    "asst-content-empty": (_asst_content(""), "EQ", "stream accumulators"),
    "asst-content-omit": (_asst_content("omit"), "EQ", "exclude_none dumps"),
    "asst-null-fields":  (_null_fields, "EQ", "message.model_dump() echo: refusal/audio/function_call/reasoning = null"),
    "final-toolcalls-[]": (_final_tc([]), "EQ", "vLLM's own non-stream response carries tool_calls: []"),
    "args-pretty":       (_args(_pretty), "EQ", "arguments re-serialised with indentation"),
    "args-ascii-escaped": (_args(_escaped), "EQ", "arguments re-serialised with ensure_ascii"),
    "args-dict":         (_args(_asdict), "VALID", "arguments as object (Ollama-style clients, gateways)"),
    "args-empty-string": (_args(_zero("")), "VALID", "zero-arg call accumulated from a stream"),
    "args-null-string":  (_args(_zero("null")), "VALID", "zero-arg call, arguments 'null' (vllm#43851)"),
    "id-openai":         (_reid(lambda i, n: "call_" + _h(i)), "EQ", "OpenAI ids (history from another provider)"),
    "id-anthropic":      (_reid(lambda i, n: "toolu_01" + _h(i, 22)), "EQ", "Anthropic ids via gateway"),
    "id-9char":          (_reid(lambda i, n: _h(i, 9)), "EQ", "Mistral-style ids"),
    "id-kimi":           (_reid(lambda i, n: f"functions.{n}:{i}"), "EQ", "Kimi-style ids"),
    "id-uuid-long":      (_reid(lambda i, n: "chatcmpl-tool-" + _h(i, 32) + _h(i + 99, 32)), "EQ", "long ids"),
    "id-empty":          (_reid(lambda i, n: ""), "VALID", "empty id (some local backends emit none)"),
    "tc-no-type":        (_tc_field(lambda i, tc: tc.pop("type", None)), "VALID", "tool_calls without type"),
    "tc-index":          (_tc_field(lambda i, tc: tc.__setitem__("index", i)), "EQ", "stream deltas replayed with index"),
    "tool-name":         (_tool_name, "EQ", "tool message carries name"),
    "reasoning->reasoning_content": (_reasoning("reasoning_content"), "EQ", "older clients / other backends (vllm#33616)"),
    "reasoning+reasoning_content":  (_reasoning("both"), "EQ", "gateways that mirror both fields"),
    "reasoning-empty":   (_reasoning("empty"), "EQ", "reasoning: '' on a non-thinking turn (ollama#18916)"),
    "developer-role":    (_developer, "VALID", "developer instead of system (Agents SDK, Codex)"),
    "system-two":        (_system_two, "VALID", "two system messages"),
    "user-two":          (_user_two, "VALID", "two consecutive user messages"),
    "tool-reorder":      (_tool_reorder, "VALID", "parallel results returned in completion order"),
    "asst-split":        (_asst_split, "VALID", "text and calls of one turn as two assistant messages"),
    "tool-trailing-newline": (_trailing_ws, "VALID", "tool output ending in newline"),
    "empty-assistant":   (_empty_asst, "VALID", "empty turn replayed (opencode#60292)"),
    "orphan-tool-result": (_orphan, "INVALID", "trimmed history: result without its call (vllm#66383)"),
    "missing-tool-result": (_missing_result, "INVALID", "cancelled tool: call without result"),
}


def judge(base_prompt, st, out, expect, sent):
    if st != 200:
        return ("CRASH" if st >= 500 else "REJECT"), out
    if out == base_prompt:
        return "ok", None
    ce, ca = set(CAN.findall(base_prompt)), set(CAN.findall(out))
    want = {c for c in CAN.findall(json.dumps(sent))}
    lost = sorted(core.kind_of(c) for c in (ce & want) - ca)
    art = ARTIFACT.search(out)
    if art and not ARTIFACT.search(base_prompt):
        return "ARTIFACT", {"artifact": out[max(0, art.start() - 60):art.end() + 60], "lost": lost}
    if lost:
        return "LOSS", {"lost": lost, **core.snippet(base_prompt, out)}
    if expect == "INVALID":
        return "accepted", None
    ids = re.compile(r"call_?[0-9a-f]{5,}|toolu_01\w+|chatcmpl-tool-\w+|functions\.\w+:\d+|\b[0-9a-f]{9}\b|call\d{5}")
    if ids.sub("<ID>", out) == ids.sub("<ID>", base_prompt):
        return "ok", None
    if core.norm(out) == core.norm(base_prompt):
        return "drift", core.snippet(base_prompt, out)
    if expect == "VALID":
        return "ok*", None          # different text is expected for a different-but-legal history; nothing was lost
    return "DIFF", core.snippet(base_prompt, out)


def run_backend(name):
    be = core.Backend(B.base(name), B.model(name))
    if not be.calibrate():
        return name, None
    S, meta = core.build_alphabet(be)
    rows = []
    for sk in ("C", "P", "R", "N", "Z", "U"):
        if sk not in S:
            continue
        bl = baseline(be, S[sk])
        if not bl:
            continue
        for hk, msgs in bl.items():
            st, base_prompt = render(be, msgs)
            if st != 200:
                rows.append({"backend": name, "shape": sk + "/" + hk, "op": "(baseline)", "verdict": "REJECT", "detail": base_prompt})
                continue
            for on, (op, expect, src) in OPS.items():
                try:
                    mm = op(msgs)
                except Exception:  # noqa
                    mm = None
                if mm is None:
                    continue
                st2, out = render(be, mm)
                v, det = judge(base_prompt, st2, out, expect, mm)
                rows.append({"backend": name, "shape": sk + "/" + hk, "op": on, "expect": expect, "verdict": v, "detail": det})
    return name, rows


if __name__ == "__main__":
    from concurrent.futures import ThreadPoolExecutor
    names = sys.argv[1:] or [n for n in B.ZOO if B.alive(n)]
    allrows, skipped = [], []
    # one backend per process would be cleaner; build_alphabet keeps a module-global FINAL, so stay sequential
    for n in names:
        nm, rows = run_backend(n)
        if rows is None:
            skipped.append(nm)
            continue
        allrows += rows
    json.dump(allrows, open(B.RUN + "/spell.json", "w"), indent=1, ensure_ascii=False)
    names = [n for n in names if n not in skipped]
    bad = {}
    for r in allrows:
        if r["verdict"] not in ("ok", "ok*", "accepted"):
            bad.setdefault(r["op"], {}).setdefault(r["backend"], set()).add(r["verdict"])
    code = {"REJECT": "R", "CRASH": "X", "LOSS": "L", "ARTIFACT": "A", "DIFF": "D", "drift": "w"}
    print(f"{'operator':30s}" + "".join(f"{b[:7]:>8s}" for b in names))
    for on in list(OPS) + ["(baseline)"]:
        if on not in bad:
            continue
        print(f"{on:30s}" + "".join(f"{''.join(sorted(code[v] for v in bad[on].get(b, []))) or '.':>8s}" for b in names))
    print(f"\n{len(allrows)} checks on {len(names)} backends; skipped (not calibrated): {skipped}")
    print("R reject  X 5xx  L canary lost  A artifact in prompt  D other model-visible difference  w whitespace drift")
