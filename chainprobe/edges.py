"""Delegation edges: is a history written under backend A's rules portable to backend B?

Handoff, sub-agent hand-back, gateway fallback and model switching all do the same thing:
replay the conversation held by the client of A to B.  For every legit model behaviour s
and every ordered pair (A, B):
  H_A   = the request-level history a faithful client holds after A's model did s
          (A's own call ids, reasoning fields, content spelling - produced by the real frontend of A)
  send H_A to B and look at B's token boundary:
     REJECT   B's frontend refuses the request (4xx/5xx)       -> the delegation fails, forever (history is replayed)
     LOSS     B's model does not see something A's model saw   -> silent
     design   ... but B would not show it for its own history either (template drops it by design)
Results: /bulk/agent-serving/cp/edges.json
"""
import json
import re
import sys

import backends as B
import core
import drivers as D

STEPS = ["C", "P", "D", "R", "N", "Z", "U"]
ITEMS = re.compile(r"CANARY_(?:think|pre|res\w+?)_XQZ|Paris|Tokyo|Oslo")


def history_after(be, step):
    """Run the plain loop on A; return the messages of the 2nd request (history incl. A's turn + tool results)."""
    run = D.make("raw", be.base, be.model)
    be.reset([step["action"], core.FINAL])
    D.EXEC.clear()
    try:
        run("Q " + D.C("user"))
    except Exception:  # noqa
        return None
    bodies = [json.loads(h["req"]) for h in be.http() if h["path"].endswith("/chat/completions") and not h["ref"]]
    return bodies[1]["messages"] if len(bodies) > 1 else None


def see(be, messages):
    """What B's model would receive for this history: (status, prompt text | error)."""
    be.h.post(be.base + "/puppet/reset")
    r = be.h.post(be.base + "/v1/chat/completions", headers={"X-Puppet-Ref": "1"},
                  json={"model": be.model, "messages": messages, "tools": D.TOOLS, "max_tokens": 1})
    if r.status_code != 200:
        try:
            return r.status_code, r.json().get("error", {}).get("message", r.text)[:240]
        except Exception:  # noqa
            return r.status_code, r.text[:240]
    tr = be.trace()
    return 200, tr[-1]["prompt_text"]


if __name__ == "__main__":
    names = sys.argv[1:] or [n for n in B.ZOO if B.alive(n)]
    bes, alpha = {}, {}
    for n in names:
        be = core.Backend(B.base(n), B.model(n))
        if not be.calibrate():
            continue
        bes[n] = be
        alpha[n] = core.build_alphabet(be)[0]
    names = list(bes)
    hist = {(a, s): history_after(bes[a], alpha[a][s]) for a in names for s in STEPS if s in alpha[a]}
    native = {}           # what B shows its own model for its own history of step s
    for (b, s), h in hist.items():
        st, p = see(bes[b], h) if h else (None, None)
        native[(b, s)] = set(ITEMS.findall(p)) if st == 200 else None
    out = []
    for s in STEPS:
        print(f"\n-- history shape {s}: rows = written by A, columns = read by B   (. ok, R reject, L silent loss, d dropped by B's design)")
        print(f"{'A / B':11s}" + "".join(f"{b[:7]:>8s}" for b in names))
        for a in names:
            h = hist.get((a, s))
            if not h or native.get((a, s)) is None:
                continue
            row = ""
            for b in names:
                st, p = see(bes[b], h)
                if st != 200:
                    row += f"{'R':>8s}"
                    out.append({"shape": s, "A": a, "B": b, "verdict": "reject", "status": st, "error": p})
                    continue
                lost = native[(a, s)] - set(ITEMS.findall(p))
                if not lost:
                    row += f"{'.':>8s}"
                    continue
                by_design = native.get((b, s)) is not None and not (lost & native[(b, s)])
                kinds = sorted({core.kind_of(x) if x.startswith("CANARY") else "call-args" for x in lost})
                row += f"{'d' if by_design else 'L':>8s}"
                out.append({"shape": s, "A": a, "B": b, "verdict": "design-drop" if by_design else "loss", "lost": kinds})
            print(f"{a:11s}" + row)
    json.dump(out, open(B.RUN + "/edges.json", "w"), indent=1, ensure_ascii=False)
    import collections
    print("\n== reject reasons")
    for (b, msg), n in collections.Counter((o["B"], re.sub(r"call\w+|chatcmpl-tool-\w+|[0-9a-f]{8,}", "<id>", o["error"])[:150]) for o in out if o["verdict"] == "reject").most_common(14):
        print(f"  {n:3d}x B={b:10s} {msg}")
    print("== silent loss (not by B's design)")
    for (b, k, sh), n in collections.Counter((o["B"], ",".join(o["lost"]), o["shape"]) for o in out if o["verdict"] == "loss").most_common(16):
        print(f"  {n:3d} writers -> B={b:10s} shape {sh}: B's model does not see: {k}")
    tot = len(names) * (len(names) - 1)
    print(f"\n{len(names)} backends, {tot} cross-model edges per shape")
