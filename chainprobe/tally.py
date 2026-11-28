"""Consolidated count of candidate defects across everything chainprobe ran.  python tally.py"""
import collections
import glob
import json
import os

import backends as B

R = B.RUN
rows = []      # (system, layer, component, root_cause, tier-notes)


def load(p, default=None):
    try:
        return json.load(open(p))
    except Exception:  # noqa
        return default


# 1. vLLM parsers
cons = load(R + "/fe_bugs_conservative.json", [])
idx = {(x["component"], x["root_cause"]): x["status"] for x in load(R + "/repros/index.json", [])}
real = {tuple(x) for x in (load(R + "/real_confirmed.json", {}) or {}).get("confirmed", [])}
nov = {(x["component"], x["root_cause"]): x["match"] for x in load(R + "/novelty.json", [])}
for c in cons:
    k = (c["component"], c["root_cause"])
    rows.append({"system": "vLLM 0.34.0", "layer": "ambiguous-by-spec" if c["root_cause"].startswith("AMBIG") else "tool/reasoning parser",
                 "component": c["component"], "root_cause": c["root_cause"], "deterministic_repro": idx.get(k, "").startswith("DETERMINISTIC+SELF"),
                 "real_model": k in real, "known": nov.get(k)})
for comp, rc in (load(R + "/real_confirmed.json", {}) or {}).get("real_only", []):
    rows.append({"system": "vLLM 0.34.0", "layer": "tool/reasoning parser (seen only with real model output)", "component": comp, "root_cause": rc,
                 "deterministic_repro": True, "real_model": True, "known": None})
# 2. vLLM API surfaces (API-specific only)
for o in load(R + "/api_findings.json", []):
    if o["symptom"].startswith("http-400") and o["api"] == "messages":
        rows.append({"system": "vLLM 0.34.0", "layer": "Anthropic Messages endpoint", "component": "anthropic/serving", "root_cause": "invalid tool arguments from the parser answered with HTTP 400 (client error)",
                     "deterministic_repro": True, "real_model": False, "known": None})
    if o["symptom"].startswith("http-500") and o["api"] == "responses":
        for b in o["backends"]:
            rows.append({"system": "vLLM 0.34.0", "layer": "Responses endpoint", "component": f"responses x tool:{B.ZOO[b][2]}", "root_cause": "plain tool call -> HTTP 500 (chat endpoint is fine)",
                         "deterministic_repro": True, "real_model": False, "known": None})
    if o["symptom"] == "call-dropped" and o["api"] == "responses" and "single-call" in o["families"]:
        for b in o["backends"]:
            rows.append({"system": "vLLM 0.34.0", "layer": "Responses endpoint", "component": f"responses x tool:{B.ZOO[b][2]}", "root_cause": "plain tool call dropped (chat endpoint is fine)",
                         "deterministic_repro": True, "real_model": False, "known": None})
# 3. vLLM request side
for comp, rc in (("chat template: MiniMax-M2", "second system message silently dropped"), ("chat template: Gemma 4", "orphan tool result silently dropped"),
                 ("request normalisation x gpt-oss", "tool-call arguments string passed through un-normalised")):
    rows.append({"system": "vLLM 0.34.0", "layer": "request side (history spelling)", "component": comp, "root_cause": rc, "deterministic_repro": True, "real_model": False, "known": None})
# 4. SGLang
for o in load(R + "/sg_bugs.json", []):
    rows.append({"system": "SGLang 0.5.23", "layer": "tool detector", "component": o["detector"], "root_cause": o["root_cause"], "deterministic_repro": True, "real_model": False, "known": None})
have = {(r["component"], r["root_cause"]) for r in rows}
for o in (load(R + "/sg_reason_bugs.json", {}) or {}).get("bugs", []):
    if "GptOss" in o["detector"] or (o["detector"].startswith("ResponseTemplate")):
        continue                                   # format source not validated for these / ambiguous
    if o["paths"] == ["stream"] and o["example"]["mode"] == "sall" and "Qwen25Detector" in o["detector"]:
        if ("Qwen25Detector", "single call (chunking)") in have:
            continue
        o = dict(o, detector="Qwen25Detector", root_cause="single call (chunking)")
        if (o["detector"], o["root_cause"]) in have:
            continue
    have.add((o["detector"], o["root_cause"]))
    rows.append({"system": "SGLang 0.5.23", "layer": "reasoning detector (x tool detector)", "component": o["detector"], "root_cause": o["root_cause"], "deterministic_repro": True, "real_model": False, "known": None})
# 4b. mlx-lm (families that depend on mlx-lm's own reasoning handling are not modelled by the harness: excluded)
for o in (load(R + "/mlx_bugs.json", {}) or {}).get("bugs", []):
    if o["root_cause"] in ("json-in-reasoning", "reasoning-only", "truncated-inside-reasoning"):
        continue
    rows.append({"system": "mlx-lm 0.32.2", "layer": "tool parser", "component": o["parser"], "root_cause": o["root_cause"], "deterministic_repro": True, "real_model": False, "known": None})
# 4c. Ollama: integers above 2^53 losing precision is one shared root cause (arguments decoded as float64), counted once
ob = (load(R + "/ollama_bugs.json", {}) or {}).get("bugs", [])
shared = [o for o in ob if o["root_cause"] == "argument type fidelity" and set(o["symptoms"]) <= {"arg-nested-changed"}]
if shared:
    rows.append({"system": "Ollama 0.40.17", "layer": "tool-call argument decoding (shared)", "component": "api / all parsers",
                 "root_cause": f"integers above 2^53 in tool arguments lose precision (seen on {len(shared)} parsers)", "deterministic_repro": True, "real_model": False, "known": None})
for o in ob:
    if o in shared:
        continue
    rows.append({"system": "Ollama 0.40.17", "layer": "model parser", "component": o["parser"], "root_cause": o["root_cause"], "deterministic_repro": True, "real_model": False, "known": None})
for x in load(R + "/real_ollama.json", []):
    hit = [r for r in rows if r["system"].startswith("Ollama") and r["component"] == x["component"].replace("gemma4-no-thinking", "gemma4-no-thinking") and r["root_cause"] == x["root_cause"]]
    if hit:
        hit[0]["real_model"] = True
    else:
        rows.append({"system": "Ollama 0.40.17", "layer": "seen only with real model output", "component": x["component"], "root_cause": x["root_cause"],
                     "deterministic_repro": True, "real_model": True, "known": None})
# real-model evidence for SGLang / mlx-lm
for x in load(R + "/real_cross.json", []):
    hit = [r for r in rows if r["system"].startswith(x["system"]) and r["component"] == x["component"] and r["root_cause"] == x["root_cause"]]
    if hit:
        hit[0]["real_model"] = True
    else:
        rows.append({"system": "SGLang 0.5.23" if x["system"] == "SGLang" else "mlx-lm 0.32.2", "layer": "seen only with real model output", "component": x["component"],
                     "root_cause": x["root_cause"], "deterministic_repro": True, "real_model": True, "known": None})
# 5. client side
# (the LiteLLM chain uses a hand-written loop, so its loop behaviour is ours and is not counted)
FW = {"langgraph": "LangGraph 1.2.24 + langchain-openai", "agents": "OpenAI Agents SDK 0.25.0", "pydanticai": "pydantic-ai 2.71.0",
      "llamaindex": "LlamaIndex 0.14.26", "autogen": "AutoGen 0.7.5"}
cls = collections.defaultdict(set)
for d in ("results", "results2"):
    for fn in glob.glob(f"{R}/{d}/*.jsonl"):
        L = [json.loads(x) for x in open(fn)]
        if not L or not L[0].get("meta", {}).get("calibration"):
            continue
        for r in L[1:]:
            fw = r["driver"].replace("-stream", "")
            if fw not in FW:
                continue
            for v in r["violations"]:
                lab = v["label"]
                if "executed a call the model never completed" in lab or ("raw markup" in lab and "fault" in lab):
                    cls[(fw, "ignores finish_reason=length: a cut-off call is executed, or its raw markup is returned as the answer")].add(r["backend"])
                elif lab.startswith("model lost: reasoning") and v["blame"] == "framework":
                    cls[(fw, "drops the model's reasoning when replaying the turn (templates that keep it see a different history)")].add(r["backend"])
                elif "returned success with empty" in lab:
                    cls[(fw, "an empty / thinking-only model turn is returned as a successful empty answer")].add(r["backend"])
                elif "executed with altered arguments" in lab and v["blame"] == "framework":
                    cls[(fw, "executes a call with arguments that differ from the frontend's response")].add(r["backend"])
                elif "complete call never executed" in lab and v["blame"] == "framework":
                    cls[(fw, "a complete call in the frontend's response is not executed")].add(r["backend"])
                elif "returned success with other text" in lab and "fault" not in lab and v["sev"] == "S1":
                    cls[(fw, "returns text other than the model's final answer on legitimate behaviour")].add(r["backend"])
gaps = []
for (fw, c), bs in sorted(cls.items()):
    if len(bs) < 5:
        continue
    if c.startswith("an empty"):
        gaps.append((FW[fw], c, len(bs)))            # robustness gap, arguably by design: listed, not counted
        continue
    if c.startswith("returns text other") and len(bs) < 40:
        continue                                      # a consequence of frontend defects (cut-off text), not the framework's own
    if True:
        rows.append({"system": FW[fw], "layer": "agent framework / SDK", "component": fw, "root_cause": c + f"  [{len(bs)} backends]", "deterministic_repro": True, "real_model": False, "known": None})
json.dump(rows, open(R + "/tally.json", "w"), indent=1, ensure_ascii=False)
core_rows = [r for r in rows if r["layer"] != "ambiguous-by-spec"]
print(f"TOTAL candidate defects (conservative, ambiguous excluded): {len(core_rows)}   (+{len(rows) - len(core_rows)} ambiguous)")
t = collections.Counter((r["system"], r["layer"]) for r in core_rows)
for (s, l), n in sorted(t.items()):
    print(f"  {n:4d}  {s:36s} {l}")
print("deterministic + self-contained repro:", sum(1 for r in core_rows if r["deterministic_repro"]))
print("reproduced with real model output:   ", sum(1 for r in core_rows if r["real_model"]))
k = collections.Counter(r["known"] for r in core_rows if r["system"].startswith("vLLM") and r["layer"] == "tool/reasoning parser")
print("vLLM parser candidates vs known issues (2026-05..11 pool):", dict(k))
print("\nnot counted - robustness gaps:", [(a, n) for a, c, n in gaps])
print("\nclient side:")
for r in rows:
    if r["layer"] == "agent framework / SDK":
        print(f"   {r['system'][:34]:34s} {r['root_cause'][:120]}")
