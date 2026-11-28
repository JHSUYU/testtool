"""T7: can the oracle tell an intended lossy transformation from a bug?

Naive oracle (O1 append-only):   prompt[t+1] must start with prompt[t] + emission[t].
  -> flags the chat template's own by-design rewrites (Qwen3 drops <think> blocks that
     precede the last user message) on every chain.

Template-relative oracle:        the puppet knows the TRUE structured history (what the
  model really emitted, what the tools really returned).  Render it with the SAME chat
  template: expected[t] = T(H_true[t]).  Compare with what the model actually received.
  Anything the template discards by design is discarded on both sides, so what is left
  is exactly what the chain (parser + framework + adapter) changed AND the model can see.

Session: user A -> (think+text+call) -> tool -> (think+answer); user B -> answer.
"""
import copy
import os
import sys

import httpx
from transformers import AutoTokenizer

import chains as CH

sys.argv = sys.argv[:1]
import t3_fault_persistence as T3  # noqa: E402  (reuses the 5 two-user-turn framework drivers)

base = "http://localhost:18000"
CH.MODEL = "Qwen/Qwen3-8B"
C = CH.C
tok = AutoTokenizer.from_pretrained(CH.MODEL)

STEP1 = {"reasoning": "need Paris " + C("thinkA1"), "content": "Checking. " + C("preA"),
         "tool_calls": [{"name": "get_weather", "arguments": {"city": "Paris"}}]}
STEP2 = {"reasoning": "sunny, answer " + C("thinkA2"), "content": "A-done " + C("finalA")}
STEP3 = {"content": "B-done " + C("finalB")}
UA, UB = "Question A " + C("userA"), "Question B " + C("userB")


def as_msg(a):
    m = {"role": "assistant", "content": a.get("content") or ""}
    if a.get("reasoning"):
        m["reasoning_content"] = m["reasoning"] = a["reasoning"]
    if a.get("tool_calls"):
        m["tool_calls"] = [{"id": f"call{i:05d}", "type": "function", "function": {"name": t["name"], "arguments": t["arguments"]}}
                           for i, t in enumerate(a["tool_calls"])]
    return m


TOOL = {"role": "tool", "content": CH.run_tool("get_weather", {"city": "Paris"})}
H_TRUE = {  # true history in front of model request t
    1: [{"role": "user", "content": UA}, as_msg(STEP1), TOOL],
    2: [{"role": "user", "content": UA}, as_msg(STEP1), TOOL, as_msg(STEP2), {"role": "user", "content": UB}],
}


def tail(prompt):
    """Everything from the first assistant turn on (the system/tools header differs per framework)."""
    i = prompt.find("<|im_start|>assistant")
    return prompt[i:] if i >= 0 else ""


def norm(s):
    return "".join(s.split())


def classify(expected, actual):
    if expected == actual:
        return "clean"
    if norm(expected) == norm(actual):
        return "byte drift only (whitespace)"
    lost = [k for k in ("thinkA1", "thinkA2", "preA", "tool_Paris", "finalA", "userB") if C(k) in expected and C(k) not in actual]
    return "MODEL-VISIBLE LOSS: " + ",".join(lost) if lost else "MODEL-VISIBLE CHANGE"


if __name__ == "__main__":
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    print(f"{'chain':19s} {'request':24s} {'naive append-only':20s} template-relative oracle")
    for fw, (mk, stream) in T3.FRAMEWORKS.items():
        CH.set_script(base, [copy.deepcopy(STEP1), copy.deepcopy(STEP2), copy.deepcopy(STEP3)])
        turn = mk(stream)
        turn(UA)
        turn(UB)
        tr = CH.get_trace(base)
        for t, label in ((1, "A: after tool result"), (2, "B: next user turn")):
            if t >= len(tr):
                print(f"{fw:19s} {label:24s} (no such request)")
                continue
            naive = "ok" if tr[t]["prompt_text"].startswith(tr[t - 1]["prompt_text"] + tr[t - 1]["emitted_text"]) else "VIOLATION"
            expected = tail(tok.apply_chat_template(copy.deepcopy(H_TRUE[t]), tokenize=False, add_generation_prompt=True))
            actual = tail(tr[t]["prompt_text"])
            print(f"{fw:19s} {label:24s} {naive:20s} {classify(expected, actual)}", flush=True)
