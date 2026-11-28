"""Cross-chain replay: histories that real frameworks built against one backend, sent to every other backend.

This is what a model switch, a provider fallback or a hand-off to an agent on another model does to a conversation:
the same request body arrives at a different frontend.  For each (history, target backend):

  ACCEPT   the target answers (a rejection of a history that another backend produced and accepted is a wedge
           for any session that moves here)
  CARRY    every canary the request carries in content, tool arguments or tool results appears in the prompt the
           target's model receives (nothing silently dropped by normalisation or the template)
  PARSE    a plain tool call emitted after this history is returned as that call (parsing does not depend on what
           the history looks like)

  python -m conv.replay [backends...]   -> /bulk/agent-serving/cp/conv_replay/<backend>.jsonl
  python -m conv.replay report          -> conv_replay_findings.json
"""
import collections
import glob
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import backends as B  # noqa: E402

from . import check as K  # noqa: E402
from . import common as M  # noqa: E402
from . import run as R  # noqa: E402

OUT = B.RUN + "/conv_replay"
NEXT = {"content": "", "tool_calls": [M.call("get_weather", city="Zedtown")]}


def corpus(per_key=2):
    """At most `per_key` histories per (framework, topology, scenario, agent, user turn, size): different source backends."""
    pick = collections.defaultdict(list)
    for f in sorted(glob.glob(R.CORPUS + "/*.json")):
        d = json.load(open(f))
        fr = d["from"]
        key = (fr["fw"], fr["topology"], fr["scenario"], fr["agent"], fr["turn"], len(d["messages"]))
        if len(pick[key]) < per_key and fr["backend"] not in [x["from"]["backend"] for x in pick[key]]:
            d["id"] = os.path.basename(f)[:-5]
            pick[key].append(d)
    return [x for v in pick.values() for x in v]


def one(name):
    held = R.lock([name])
    S = R.Side(name)
    os.makedirs(OUT, exist_ok=True)
    f = open(f"{OUT}/{name}.jsonl", "w")
    if not S.cal:
        f.write(json.dumps({"skipped": "not calibrated", "backend": name}) + "\n")
        return
    sel = OUT + "/_items.json"                   # chosen once by the parent process
    items = json.load(open(sel)) if os.path.exists(sel) else corpus()
    n = bad = 0
    for d in items:
        S.reset()
        S.script([{"match": None, "actions": [S.fit(NEXT)]}])
        body = {"model": S.model, "messages": d["messages"]}
        if d.get("tools"):
            body["tools"] = d["tools"]
        try:
            r = S.h.post(S.base + "/v1/chat/completions", json=body)
        except Exception as e:  # noqa
            f.write(json.dumps({"id": d["id"], "from": d["from"], "target": name, "v": [{"kind": "accept:no-response", "msg": type(e).__name__}]}) + "\n")
            continue
        V = []
        if r.status_code >= 400:
            V.append({"kind": "accept:rejected", "status": r.status_code, "msg": re.sub(r"[0-9a-f]{8,}", "#", r.text)[:200],
                      "source_accepted": d["from"]["source_outcome"] == "ok", "same_backend": d["from"]["backend"] == name})
        else:
            tr = [t for t in S.be.trace() if not t.get("ref")]
            prompt = tr[-1]["prompt_text"] if tr else ""
            for can, where in K.canaries_by_place(d["messages"]).items():
                if "assistant.reasoning" in where:
                    continue
                if can not in prompt:
                    V.append({"kind": "carry:not-rendered", "where": sorted(where)[0], "canary": can})
            try:
                m = r.json()["choices"][0]["message"]
                calls = [(t["function"]["name"], K.loads(t["function"]["arguments"])) for t in m.get("tool_calls") or []]
            except Exception:  # noqa
                calls = None
            has_tool = any(t["function"]["name"] == "get_weather" for t in d.get("tools") or [])
            if has_tool and calls != [("get_weather", {"city": "Zedtown"})]:
                V.append({"kind": "parse:call-after-history-not-returned", "got": str(calls)[:120]})
        n += 1
        bad += bool(V)
        if V:
            f.write(json.dumps({"id": d["id"], "from": d["from"], "target": name, "n_msgs": len(d["messages"]), "v": V}, ensure_ascii=False) + "\n")
    f.write(json.dumps({"summary": True, "target": name, "histories": n, "with_violation": bad}) + "\n")
    print(f"[replay -> {name}] {n} histories, {bad} with a violation", flush=True)
    for h in held:
        h.close()


def report():
    F = collections.defaultdict(lambda: {"n": 0, "fws": set(), "scen": set(), "ex": None, "sources": set()})
    tot = {}
    for fn in sorted(glob.glob(OUT + "/*.jsonl")):
        for l in open(fn):
            r = json.loads(l)
            if r.get("summary"):
                tot[r["target"]] = (r["histories"], r["with_violation"])
                continue
            if "v" not in r:
                continue
            for v in r["v"]:
                if v["kind"] == "carry:not-rendered" and re.match(r"CANARY_c?r\d", v.get("canary", "")):
                    continue        # reasoning that a response carried as text: templates remove reasoning from history by design
                if v["kind"] == "accept:rejected" and re.search(r"strict tools|tool_choice", v.get("msg", "")):
                    continue        # refuses the tool definitions of the request, whatever the history
                if v["kind"] == "accept:rejected":
                    mech = "rejects: " + re.sub(r"\d+", "N", re.sub(r'"(param|code|type)":[^,}]*[,}]', "", v["msg"]))[:110]
                elif v["kind"] == "carry:not-rendered":
                    mech = "drops " + v["where"]
                else:
                    mech = v["kind"]
                f = F[(r["target"], mech)]
                f["n"] += 1; f["fws"].add(r["from"]["fw"]); f["scen"].add(r["from"]["scenario"]); f["sources"].add(r["from"]["backend"])
                f["ex"] = f["ex"] or {"history": r["id"], "from": r["from"], **v}
    out = [{"target": k[0], "mechanism": k[1], "histories": f["n"], "frameworks": sorted(f["fws"]), "scenarios": sorted(f["scen"]),
            "source_backends": sorted(f["sources"]), "example": f["ex"]} for k, f in sorted(F.items(), key=lambda kv: (kv[0][0], -kv[1]["n"]))]
    json.dump({"targets": tot, "findings": out}, open(B.RUN + "/conv_replay_findings.json", "w"), indent=1, ensure_ascii=False)
    print(f"{len(tot)} target backends, {sum(a for a, _ in tot.values())} replays, {sum(b for _, b in tot.values())} with a violation; findings (target x mechanism): {len(out)}")
    for o in out:
        print(f"  {o['target']:12s} {o['mechanism'][:95]:95s} n={o['histories']:4d} fw={','.join(o['frameworks'])[:40]}")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args and args[0] == "report":
        report()
    elif args and args[0] == "one":
        one(args[1])
    else:
        names = args or [n for n in B.ZOO if B.alive(n)]
        os.makedirs(OUT, exist_ok=True)
        json.dump(corpus(), open(OUT + "/_items.json", "w"))
        ps = [subprocess.Popen([sys.executable, "-m", "conv.replay", "one", n], cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                               stderr=subprocess.DEVNULL) for n in names]
        for p in ps:
            p.wait()
        report()
