"""Draft issue reports (NOT filed) for the candidates reproduced with real model output.  -> ../reports/*.md"""
import glob
import json
import os
import re

import backends as B
import realcheck

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "reports")
os.makedirs(OUT, exist_ok=True)
for f in glob.glob(OUT + "/*.md"):
    os.remove(f)
n = 0
idx = []
for fn in sorted(glob.glob(B.RUN + "/real/*__*.json")):
    b, model = os.path.basename(fn)[:-5].split("__")
    if b in ("holo2", "qwen3json", "hermes3"):
        continue
    meta = json.loads(open(f"{B.RUN}/fe/{b}.jsonl").readline())["meta"]
    port, repo, tp, rp, extra = B.ZOO[b]
    seen = set()
    for r in json.load(open(fn)):
        kinds = []
        if r["X"]:
            kinds.append(("truncated-call", "A tool call cut off by max_tokens is returned as a complete tool call",
                          f"With `max_tokens` such that generation stops after token {r['X'][0]['cut']} of {r['X'][0]['of']} of the output below, the response has "
                          f"`finish_reason={r['X'][0]['finish']}` and a tool call `{json.dumps(r['X'][0]['call'], ensure_ascii=False)}` "
                          f"({', '.join(sorted({x['mode'] for x in r['X']}))}; ns = non-streaming, s1 = streaming). The model never emitted these arguments. "
                          f"Output tail at the cut: `{r['X'][0]['tail']!r}`. {len(r['X'])} cut points behave this way.",
                          "No tool call (or an explicitly incomplete one) when the call text is incomplete."))
        kc = {m: v for m, v in r["K"].items() if v["calls"] != r["ref"]["calls"]}
        if kc and (r["T"] is None or r["T"]["model_wrote_payload"]):
            m0 = sorted(kc)[0]
            kinds.append(("stream-vs-nonstream", "Streaming returns different tool calls than non-streaming for the same model output",
                          f"Non-streaming: `{json.dumps(r['ref']['calls'], ensure_ascii=False)[:300]}`. Streaming when the engine delivers tokens in batches "
                          f"(`{m0}`; s<N> = N tokens per step, sall = whole output in one step): `{json.dumps(kc[m0]['calls'], ensure_ascii=False)[:300]}`. Affected batchings: {sorted(kc)}.",
                          "The same tool calls regardless of how tokens are batched into deltas."))
        opn = meta.get("open")
        attempted = (opn in r["emission"]) if opn else any(x in r["emission"] for x in ("write_note", "mcp__fs__read-file"))
        if r["task"].startswith("prose-mentions"):
            attempted = True
        if r["T"] and r["T"]["model_wrote_payload"] and not r["T"]["frontend_faithful_nonstream"] and attempted:
            kinds.append((r["task"], f"Model output is mis-parsed ({r['task']})",
                          f"The model's output contains the requested payload verbatim, but the non-streaming response is "
                          f"calls=`{json.dumps(r['ref']['calls'], ensure_ascii=False)[:200]}` content=`{r['ref']['content'][:160]!r}`.",
                          "The tool call with the argument exactly as the model wrote it."))
        for key, title, actual, expected in kinds:
            if key in seen:
                continue
            seen.add(key)
            n += 1
            q = realcheck.tasks(meta)[r["task"]][0]
            name = f"{n:02d}-vllm-{tp}-{key}.md"
            open(os.path.join(OUT, name), "w").write(f"""# [DRAFT - not filed] {title} (`--tool-call-parser {tp}`)

- vLLM 0.34.0, `--tool-call-parser {tp}`{' `--reasoning-parser ' + rp + '`' if rp else ''} {' '.join(extra)}, served template: `{repo}`
- Real model used to obtain the output: `{model}` (greedy decoding, CPU), task `{r['task']}`
- Status: reproduced deterministically by replaying the exact model output below through the real vLLM frontend
  (engine replaced by a scripted token source). Not yet reproduced on a GPU deployment; not checked against open issues beyond a keyword search.

## Prompt
System: `{realcheck.SYS}`
User: `{q}`
Tools: get_weather, lookup, ping, edit, mcp__fs__read-file, write_note (JSON schemas in `chainprobe/fe.py`)

## Model output (verbatim)
```
{r['emission']}
```

## Actual
{actual}

## Expected
{expected}

## Replay
`python realcheck.py {('Qwen/' if 'Qwen' in model else '') + model} {b}` in `chainprobe/` (see README there); raw data in `/bulk/agent-serving/cp/real/{os.path.basename(fn)}`.
""")
            idx.append(f"- `{name}` — {tp}: {title}")
for x in json.load(open(B.RUN + "/real_cross.json")):
    n += 1
    name = f"{n:02d}-{x['system'].lower().replace('-', '')}-{re.sub(r'[^A-Za-z0-9]+', '', x['component'])}-{x['root_cause'].split()[0]}.md"
    open(os.path.join(OUT, name), "w").write(f"""# [DRAFT - not filed] {x['system']} `{x['component']}`: {x['root_cause']}

- Found by replaying real model emissions through the parser exactly as the project's server calls it
  (`chainprobe/sg.py` / `chainprobe/mlxp.py`); no engine involved.
- Evidence ({len(x['evidence'])} examples): 
""" + "\n".join(f"  - `{e}`" for e in x["evidence"]) + "\n")
    idx.append(f"- `{name}` — {x['system']} {x['component']}: {x['root_cause']}")
open(os.path.join(OUT, "INDEX.md"), "w").write("# Draft reports (none filed)\n\nGenerated by `chainprobe/mkreports.py` from findings reproduced with real model output.\n"
                                               "Each needs a human read, a check against existing issues, and ideally a run on a real deployment before filing.\n\n" + "\n".join(idx) + "\n")
print(n, "drafts in", os.path.abspath(OUT))
