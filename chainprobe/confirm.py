"""Turn candidates into reproducible reports.

  python confirm.py            for every conservative candidate: re-run its example 3x (determinism), then once more
                               from a self-contained record (exact emitted text + chunking/truncation, no alphabet code),
                               and write /bulk/agent-serving/cp/repros/NNN.json
  python confirm.py replay N   re-run one self-contained record
A candidate is DETERMINISTIC if all runs show the same symptoms; SELF-CONTAINED if the raw replay shows them too.
"""
import collections
import json
import os
import sys

import backends as B
import core
import fe

OUT = B.RUN + "/repros"
MODES = dict([("ns", None)] + [(m, c) for m, c in fe.CHUNKINGS] + [(f"sr{i}", fe.rand_chunks(i)[:400]) for i in (1, 2, 3)])
_cache = {}


def backend(name):
    if name not in _cache:
        be = core.Backend(B.base(name), B.model(name))
        be.calibrate()
        S, meta = fe.build(be)
        _cache[name] = (be, S, meta)
    return _cache[name]


def run(be, action, mode, cut, extra=None):
    a = dict(action)
    if MODES.get(mode) is not None:
        a["chunks"] = MODES[mode]
    if cut:
        a["truncate"] = cut
    r = fe.ask(be, a, mode != "ns", extra)
    t = be.trace()
    # a request rejected before generation leaves no trace: fall back to the text the action prints to
    tr = t[-1] if t else {"emit_text": be.wire(action) or ""}
    return r, tr


def observe(r):
    return {"status": r["status"], "calls": r["calls"], "content": r["content"], "reasoning": r["reasoning"], "finish": r["finish"], "error": r.get("error")}


def replay(rec):
    be = core.Backend(B.base(rec["backend"]), B.model(rec["backend"]))
    be.h.post(be.base + "/puppet/config", json=rec["puppet_config"])
    # model_output_marked keeps the data sentinels (U+E000/U+E001) around quoted markers, so that the replay spells
    # them with ordinary tokens exactly as the recorded run did
    a = {"raw": rec.get("model_output_marked") or rec["model_output"]}
    if rec["chunks"] is not None:
        a["chunks"] = rec["chunks"]
    if rec["truncate"]:
        a["truncate"] = rec["truncate"]
    extra = {"tools": [fe.sc_tool(rec["schema_variant"])]} if rec.get("schema_variant") else None
    return observe(fe.ask(be, a, rec["stream"], extra))


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "replay":
        rec = json.load(open(f"{OUT}/{int(sys.argv[2]):03d}.json"))
        got = replay(rec)
        print(json.dumps({"expected_by_model_output": rec["truth"], "observed_now": got, "same_as_recorded": got == rec["observed"]}, indent=1, ensure_ascii=False))
        sys.exit(0)
    os.makedirs(OUT, exist_ok=True)
    cons = [c for c in json.load(open(B.RUN + "/fe_bugs_conservative.json"))]
    bugs = json.load(open(B.RUN + "/fe_bugs.json"))
    tally = collections.Counter()
    index = []
    for i, c in enumerate(cons):
        exs = [(o, e) for o in bugs if (o["component"] == c["component"] or (c["component"].startswith("shared:schema") and o["family"] == "schema-spelling"
                                                                              and set(o["backends"]) & set(c["backends"])))
               and o["family"] in c["families"] for e in o["examples"] if not e.get("knob") or o["family"] == "schema-spelling"]
        status, rec = "no-rerunnable-example", None
        for o, e in exs:
            try:
                be, S, meta = backend(e["backend"])
            except Exception as ex:  # noqa
                print("backend unavailable:", e["backend"], type(ex).__name__, flush=True)
                continue
            if e["step"] not in S or e.get("mode") not in MODES:
                continue
            st = S[e["step"]]
            variant = e.get("knob") if o["family"] == "schema-spelling" else None
            extra = {"tools": [fe.sc_tool(variant)]} if variant else None
            # candidates with a quoted marker are counted in the ordinary-token spelling: record that spelling
            action = fe.plainify(st["action"], st["markers"]) if st.get("markers") else st["action"]
            marked = be.wire(action) if st.get("markers") else None
            obs = []
            for _ in range(3):
                r, tr = run(be, action, e["mode"], e.get("cut"), extra)
                obs.append(observe(r))
            if not all(x == obs[0] for x in obs):
                status = "NON-DETERMINISTIC"
                continue
            markup = [m for m in (meta["open"], meta["close"], meta.get("think_open"), meta.get("think_close")) if m]
            sym = fe.check(st, r, markup) if not e.get("cut") else ["(truncation relation)"]
            if not sym:
                status = "example shows no symptom when re-run"
                continue
            eos = meta["eos"] or ""
            rec = {"id": i, "component": c["component"], "root_cause": c["root_cause"], "family": o["family"], "backend": e["backend"],
                   "serve": {"model": B.model(e["backend"]), "tool_call_parser": B.ZOO[e["backend"]][2], "reasoning_parser": B.ZOO[e["backend"]][3],
                             "extra_args": B.ZOO[e["backend"]][4], "vllm": "0.34.0"},
                   "puppet_config": be.h.post(be.base + "/puppet/config", json={}).json(),
                   "model_output": tr["emit_text"].split(eos)[0] if eos and eos in tr["emit_text"] else tr["emit_text"],
                   "model_output_marked": marked, "schema_variant": variant,
                   "stream": e["mode"] != "ns", "chunks": MODES[e["mode"]], "truncate": e.get("cut"),
                   "truth": st["truth"], "observed": obs[0], "symptoms": sym}
            got = replay(rec)
            rec["self_contained"] = got == rec["observed"]
            status = "DETERMINISTIC+SELF-CONTAINED" if rec["self_contained"] else "DETERMINISTIC (raw replay differs)"
            if rec["self_contained"]:
                break
        tally[status] += 1
        index.append({"id": i, "component": c["component"], "root_cause": c["root_cause"], "status": status,
                      "backend": rec["backend"] if rec else None, "family": rec["family"] if rec else None})
        if rec:
            json.dump(rec, open(f"{OUT}/{i:03d}.json", "w"), indent=1, ensure_ascii=False)
    json.dump(index, open(f"{OUT}/index.json", "w"), indent=1, ensure_ascii=False)
    print(len(cons), "candidates:", dict(tally))
    amb = [x for x in index if x["root_cause"].startswith("AMBIG")]
    ok = [x for x in index if x["status"].startswith("DETERMINISTIC+SELF") and not x["root_cause"].startswith("AMBIG")]
    print(f"deterministic + self-contained, ambiguous excluded: {len(ok)}   (ambiguous: {len(amb)})")
    for x in index:
        if not x["status"].startswith("DETERMINISTIC+SELF"):
            print("  ", x["id"], x["component"], "|", x["root_cause"], "|", x["status"])
