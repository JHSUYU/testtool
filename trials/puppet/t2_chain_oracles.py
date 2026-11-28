"""T2: run one scripted 3-turn agent program through N chains; check at the model boundary.

Oracles (none of them needs to know what a "correct answer" is):
  O1 append-only : prompt[t+1] must start with prompt[t] + what the model emitted at t
  O2 delivery    : every canary the agent/tool/model produced must be in the next prompt
  O3 chain-diff  : all chains must present the same final prompt to the model
"""
import copy
import json
import sys
import traceback

import chains as CH

base = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:18000"
CH.MODEL = sys.argv[2] if len(sys.argv) > 2 else "Qwen/Qwen3-8B"
only = sys.argv[3].split(",") if len(sys.argv) > 3 else list(CH.CHAINS)
EOS_STRIP = ("<|im_end|>", "<|eot_id|>", "</s>", "<|end|>", "<|return|>", "<|call|>")


def strip_eos(s):
    return s


def first_diff(a, b):
    n = 0
    while n < min(len(a), len(b)) and a[n] == b[n]:
        n += 1
    return n


def check_append_only(trace):
    out = []
    for t in range(len(trace) - 1):
        expect = trace[t]["prompt_text"] + trace[t]["emit_text"]
        got = trace[t + 1]["prompt_text"]
        # the generation prompt may pre-open a block that emit_text completes; align on emit start
        n = first_diff(expect, got)
        if n >= len(expect):
            out.append((t + 1, "ok", ""))
        else:
            out.append((t + 1, "DIVERGE",
                        f"model emitted …{expect[max(0, n - 30):n + 70]!r}\n"
                        f"{'':15s}next prompt  …{got[max(0, n - 30):n + 70]!r}"))
    return out


def expected_canaries(turn_idx):
    """Canaries that must be visible in the prompt of turn `turn_idx` (0-based)."""
    want = {CH.C("sys"), CH.C("user"), CH.C("tooldesc")}
    for i in range(turn_idx):
        a = CH.SCRIPT[i]
        want.add(CH.C(f"pre{i + 1}")) if a.get("content") and "pre" in a["content"] else None
        want.add(CH.C(f"think{i + 1}"))
        for tc in a.get("tool_calls", []):
            want.add(CH.C("tool_" + tc["arguments"]["city"]))
    return want


results = {}
for name in only:
    CH.set_script(base, copy.deepcopy(CH.SCRIPT))
    try:
        final = CH.CHAINS[name](base)
        err = None
    except Exception as e:  # noqa
        final, err = None, f"{type(e).__name__}: {str(e)[:300]}"
    trace = CH.get_trace(base)
    results[name] = {"final": final, "err": err, "trace": trace}
    print(f"\n=== {name}: {len(trace)} model calls; final={final!r}; err={err}")
    for turn, status, detail in check_append_only(trace):
        print(f"  O1 append-only  turn {turn}->{turn + 1}: {status}")
        if detail:
            print(f"{'':15s}{detail}")
    for t, rec in enumerate(trace):
        want = expected_canaries(t)
        miss = sorted(c[7:-4] for c in want if c not in rec["prompt_text"])
        think_miss = [m for m in miss if m.startswith("think")]
        other = [m for m in miss if not m.startswith("think")]
        print(f"  O2 delivery     turn {t + 1}: missing={other or '-'}  reasoning-missing={think_miss or '-'}")

print("\n=== O3 chain-diff on the final prompt (reference = openai-chat)")
ref = results.get("openai-chat", next(iter(results.values())))["trace"]
for name, r in results.items():
    tr = r["trace"]
    if not tr or not ref:
        print(f"  {name:22s} no trace")
        continue
    a, b = ref[-1]["prompt_text"], tr[-1]["prompt_text"]
    if len(tr) != len(ref):
        print(f"  {name:22s} DIFFERENT NUMBER OF MODEL CALLS ({len(tr)} vs {len(ref)})")
    if a == b:
        print(f"  {name:22s} identical")
    else:
        n = first_diff(a, b)
        print(f"  {name:22s} DIFF at char {n}:\n{'':8s}ref  …{a[max(0, n - 40):n + 90]!r}\n{'':8s}this …{b[max(0, n - 40):n + 90]!r}")
json.dump(results, open("/bulk/agent-serving/run/t2_results.json", "w"), ensure_ascii=False, indent=1)
