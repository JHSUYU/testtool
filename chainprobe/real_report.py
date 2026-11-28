"""Which candidates are reproduced with REAL model output?  Reads /bulk/agent-serving/cp/real/*.json."""
import collections
import glob
import json
import os

import backends as B
import fe_report as R

TASK_RC = {"close-tag-in-arg": "tool delimiter inside an argument", "open-tag-in-arg": "tool delimiter inside an argument",
           "prose-mentions-open-tag": "tool delimiter in prose", "think-tag-in-arg": "think delimiter after reasoning ended",
           "prose-mentions-think-tag": "think delimiter after reasoning ended", "tool-name-charset": "tool name characters",
           "whitespace-in-arg": "argument whitespace fidelity", "parallel-calls": "multiple calls", "text-plus-call": "text next to a call",
           "plain-call": "single call (chunking)", "zero-arg": "zero-argument call", "typed-args": "argument type fidelity", "code-payload": "argument escaping"}
conf = collections.defaultdict(lambda: collections.defaultdict(list))      # (backend, model) -> root cause -> evidence
for fn in sorted(glob.glob(B.RUN + "/real/*__*.json")):
    b, model = os.path.basename(fn)[:-5].split("__")
    if b == "holo2" and "Qwen3" in model:
        continue
    try:
        opn = json.loads(open(f"{B.RUN}/fe/{b}.jsonl").readline())["meta"].get("open")
    except Exception:  # noqa
        opn = None
    for r in json.load(open(fn)):
        ref, task = r["ref"], r["task"]
        em = r["emission"]
        # the model must actually have attempted a call for an argument-level claim (small models sometimes just talk)
        attempted = (opn in em) if opn else any(n in em for n in ("write_note", "get_weather", "lookup", "ping", "edit", "mcp__fs__read-file"))
        if r["T"] is not None and task not in ("prose-mentions-open-tag", "prose-mentions-think-tag") and not attempted:
            continue
        if r["X"]:
            x = r["X"][0]
            modes = sorted({v["mode"] for v in r["X"]})
            conf[(b, model)]["truncated call returned as a call"].append(f"{task}: cut {x['cut']}/{x['of']} -> {x['call']} ({'/'.join(modes)})")
        kcalls = {m: v for m, v in r["K"].items() if v["calls"] != ref["calls"] or v["status"] != 200}
        ktext = {m: v for m, v in r["K"].items() if m not in kcalls}
        payload_task = r["T"] is not None
        if payload_task and r["T"]["model_wrote_payload"] and not r["T"]["frontend_faithful_nonstream"]:
            conf[(b, model)][TASK_RC[task]].append(f"{task}: payload in the emission, not in the non-stream result (calls={str(ref['calls'])[:80]})")
        if kcalls and (not payload_task or r["T"]["model_wrote_payload"]):
            only_multi = not ({"s1"} & set(kcalls))
            rc = TASK_RC[task]
            if ref["calls"] and task in ("plain-call", "zero-arg", "typed-args", "code-payload", "tool-name-charset", "whitespace-in-arg"):
                rc = "single call (chunking)" if only_multi else "stream differs from non-stream on a plain call"
            ex_m = sorted(kcalls)[0]
            conf[(b, model)][rc].append(f"{task}: stream({ex_m}) calls={str(kcalls[ex_m]['calls'])[:90]} vs non-stream {str(ref['calls'])[:70]}; modes {sorted(kcalls)}")
        elif ktext and (not payload_task or r["T"]["model_wrote_payload"]):
            m0 = sorted(ktext)[0]
            a, c = ref["content"], ktext[m0]["content"]
            if "".join(a.split()) != "".join(c.split()):
                if not (payload_task or task in ("text-plus-call",)):
                    continue
                conf[(b, model)][TASK_RC[task]].append(
                    f"{task}: stream({m0}) content={c[:70]!r} vs non-stream {a[:70]!r}")
        if task == "typed-args" and ref["calls"]:
            a = ref["calls"][0][1]
            f = a.get("filters") if isinstance(a, dict) else None
            if isinstance(f, dict) and isinstance(f.get("min"), str) and '"1.5"' not in em and "1.5<|\"|>" not in em:
                conf[(b, model)]["argument type fidelity"].append(f"typed-args: model wrote a bare 1.5, frontend returned the string {f.get('min')!r}")

cons = json.load(open(B.RUN + "/fe_bugs_conservative.json"))
hit, extra = [], []
print("backend <- real model : root causes reproduced with the model's own output")
for (b, model), d in sorted(conf.items()):
    tp, rp = B.ZOO[b][2], B.ZOO[b][3]
    tm, rm = R.MOD.get(("tool", tp), tp), R.MOD.get(("reasoning", rp), rp)
    print(f"\n{b} <- {model}   (tool:{tm}" + (f", reasoning:{rm})" if rp else ")"))
    for rc, ev in d.items():
        match = [c for c in cons if c["root_cause"] == rc and (f"tool:{tm}" in c["component"] or (rm and f"reasoning:{rm}" in c["component"]))]
        tag = "CANDIDATE CONFIRMED" if match else "new (not among the puppet candidates)"
        (hit if match else extra).append((b, model, rc, match[0]["component"] if match else f"tool:{tm}"))
        print(f"   [{tag}] {rc}  ({len(ev)} tasks)   e.g. {ev[0][:210]}")
uniq_hit = {(c, rc) for _, _, rc, c in hit}
uniq_new = {(c, rc) for _, _, rc, c in extra}
print(f"\ncandidates confirmed with real model output: {len(uniq_hit)}    additional findings seen only with real output: {len(uniq_new)}")
json.dump({"confirmed": sorted(uniq_hit), "real_only": sorted(uniq_new)}, open(B.RUN + "/real_confirmed.json", "w"), indent=1)
