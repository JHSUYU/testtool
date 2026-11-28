import sys, json
sys.argv = sys.argv[:1]
import chains as CH, t3_fault_persistence as T
import os
fw, fault = os.environ["FW"], os.environ["FAULT"]
CH.MODEL = "Qwen/Qwen3-8B"
r = T.run(fw, fault)
tr = CH.get_trace(T.base)
print(fw, fault, {k: r[k] for k in ("A", "A_calls", "B", "laundered")})
print("  server emitted :", repr(tr[0]["emit_text"][:200]), tr[0]["finish"])
if len(tr) > 1:
    p = tr[1]["prompt_text"]; i = p.find("<|im_start|>assistant")
    print("  model's 2nd prompt, from the faulty step on:\n   ", repr(p[i:i+900]))
