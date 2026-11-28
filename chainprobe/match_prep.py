"""Prepare batches for matching candidates against issues that other people reported.

Pool: every title-matched issue of the last twelve months in the system's own tracker (study v3 raw data, all
states).  For each candidate a shortlist is drawn mechanically: issues that mention the parser's family stem and
match a class-specific pattern.  A reader (agent or human) then decides same / related / none per candidate.

  python match_prep.py   -> /bulk/agent-serving/cp/match/batch_*.json  (+ shortlist statistics)
"""
import collections
import json
import os
import re

import backends as B

R = B.RUN
RAW = "/bulk/agent-serving/study/raw/issues/"
POOL = {"vLLM": "vllm-project__vllm.json", "SGLang": "sgl-project__sglang.json", "mlx-lm": "ml-explore__mlx-lm.json", "Ollama": "ollama__ollama.json"}
CLASS = [("truncated", r"max_tokens|truncat|finish_reason|length|incomplete|cut off|partial"),
         ("delimiter inside an argument", r"</?tool_call>|inside|argument|contain|nested|literal|</parameter>|bracket|brace|quote"),
         ("delimiter in prose", r"content|mention|leak|text|prose|literal|swallow|drop"),
         ("think delimiter", r"</?think>|reasoning|thinking"),
         ("whitespace", r"whitespace|strip|trim|newline|indent|leading|trailing"),
         ("escaping", r"escap|unicode|backslash|quote|utf|encoding"),
         ("type fidelity", r"type|integer|string|number|boolean|null|float|cast|coerc"),
         ("schema", r"schema|anyof|oneof|\$ref|nullable|\$defs|allof"),
         ("multiple calls", r"parallel|multiple|second|two tool|several|duplicate"),
         ("chunking", r"chunk|delta|stream_interval|multi-token|speculative|mtp|one delta|single delta|batch"),
         ("text next to a call", r"content before|text before|preamble|before the tool|after the tool|alongside|between"),
         ("composition", r"reasoning|thinking|content"),
         ("tool name", r"hyphen|dash|tool name|function name|mcp"),
         ("zero-argument", r"no argument|no param|empty argument|empty param|without argument|parameterless"),
         ("not enforced", r"tool_choice|required|named"),
         ("knob", r"enable_thinking|thinking"),
         ("reasoning cut", r"max_tokens|truncat|reasoning"),
         ("HTTP", r"500|400|responses|anthropic|messages"),
         ("dropped", r"system message|tool result|orphan|arguments")]


def stem(name):
    n = re.sub(r"^(tool:|reasoning:|responses x tool:)", "", name.split(" x ")[-1]).lower()
    n = re.sub(r"(_engine)?_(tool|reasoning)_parser$|detector$|_tool_parser$|toolparser$", "", n)
    m = re.match(r"[a-z]+", n)
    s = m.group(0) if m else n
    return {"deepseekv": "deepseek", "minicpm": "minicpm", "qwen": "qwen", "llama": "llama", "hy": "hunyuan", "internlm": "internlm",
            "response": "qwen", "kimi": "kimi", "glm": "glm", "minimax": "minimax", "gemma": "gemma", "granite": "granite",
            "json": "hermes", "pythonic": "pythonic", "shared": ""}.get(s, s)


def cands():
    out = []
    ex = collections.defaultdict(list)
    for o in json.load(open(R + "/fe_bugs.json")):
        ex[o["component"]].append(o)
    for c in json.load(open(R + "/fe_bugs_conservative.json")):
        if c["root_cause"].startswith("AMBIG"):
            continue
        e = next((x["examples"][0] for x in ex.get(c["component"], []) if x["family"] in c["families"] and x["examples"]), {})
        out.append({"system": "vLLM", "component": c["component"], "root_cause": c["root_cause"], "families": c["families"], "paths": c["paths"],
                    "example": {k: e.get(k) for k in ("backend", "step", "mode", "calls", "content", "finish")}})
    for c in json.load(open(R + "/fc_bugs.json"))["candidates"]:
        if c["new"]:
            out.append({"system": "vLLM", "component": c["component"], "root_cause": c["root_cause"] + " (under tool_choice=required/named)",
                        "families": [], "paths": c["modes"], "example": {k: v for k, v in (c.get("example") or {}).items() if k != "model_output"}})
    for t in json.load(open(R + "/tally.json")):
        if t["system"].startswith("vLLM") and t["layer"] != "tool/reasoning parser" and t["layer"] != "ambiguous-by-spec":
            out.append({"system": "vLLM", "component": t["component"], "root_cause": t["root_cause"] + f" [{t['layer']}]", "families": [], "paths": [], "example": {}})
    for o in json.load(open(R + "/sg_bugs.json")):
        e = o["example"]
        out.append({"system": "SGLang", "component": o["detector"], "root_cause": o["root_cause"], "families": o["families"], "paths": o["paths"],
                    "example": {"model_output": e.get("text", "")[:260], "calls": e.get("calls"), "content": e.get("content"), "mode": e.get("mode")}})
    for name, f in (("mlx-lm", "mlx_bugs.json"), ("Ollama", "ollama_bugs.json")):
        for o in json.load(open(R + "/" + f))["bugs"]:
            if o["root_cause"] in ("json-in-reasoning", "reasoning-only", "truncated-inside-reasoning"):
                continue
            e = o["example"]
            out.append({"system": name, "component": o["parser"], "root_cause": o["root_cause"], "families": o["families"], "paths": o.get("modes", []),
                        "example": {"model_output": e.get("text", "")[:260], "calls": e.get("calls"), "content": e.get("content"), "cut": e.get("cut")}})
    return out


def main():
    pools = {k: json.load(open(RAW + v))["issues"] for k, v in POOL.items()}
    C = cands()
    os.makedirs(R + "/match", exist_ok=True)
    stat = collections.Counter()
    for i, c in enumerate(C):
        c["id"] = i
        st = stem(c["component"])
        pat = next((p for k, p in CLASS if k in c["root_cause"]), r".")
        sl = []
        for it in pools[c["system"]]:
            text = ((it["title"] or "") + "\n" + (it["body"] or "")).lower()
            if st and st not in text:
                continue
            if not re.search(pat, text):
                continue
            score = (st in (it["title"] or "").lower()) * 2 + bool(re.search(pat, (it["title"] or "").lower()))
            sl.append((score, it))
        sl.sort(key=lambda x: (-x[0], -x[1]["number"]))
        c["stem"] = st
        c["shortlist"] = [{"number": it["number"], "title": it["title"], "state": it["state"], "state_reason": it["state_reason"],
                           "created": it["created_at"][:10], "body": re.sub(r"\s+", " ", re.sub(r"<details>.*?</details>", "", it["body"] or "", flags=re.S))[:650]}
                          for _, it in sl[:9]]
        stat[(c["system"], bool(c["shortlist"]))] += 1
    n = 0
    for sysname in POOL:
        cs = [c for c in C if c["system"] == sysname]
        size = 52
        for k in range(0, len(cs), size):
            json.dump(cs[k:k + size], open(f"{R}/match/batch_{n:02d}.json", "w"), indent=1, ensure_ascii=False)
            n += 1
    print(len(C), "candidates in", n, "batches;", dict(stat))
    print("bytes:", [os.path.getsize(f"{R}/match/batch_{k:02d}.json") for k in range(n)])


if __name__ == "__main__":
    main()
