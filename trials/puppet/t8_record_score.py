"""T8a: where does a REAL model fit, and does it need a GPU / deterministic serving?

Two uses of a real model, both OFFLINE and outside the test loop:
  record : run the real model once, keep what it emitted at the token boundary (seed corpus).
  score  : teacher-force a puppet behaviour through the real model and read off its
           probability (one forward pass) -> a reachability score for that behaviour.
Real model here: Qwen/Qwen3-0.6B on CPU (same chat template / tokenizer family as the
Qwen3 backend the puppet imitates).
"""
import json
import math
import sys
import time

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

NAME = "Qwen/Qwen3-0.6B"
tok = AutoTokenizer.from_pretrained(NAME)
model = AutoModelForCausalLM.from_pretrained(NAME, torch_dtype=torch.float32).eval()
torch.set_num_threads(32)

TOOLS = [{"type": "function", "function": {
    "name": "write_note", "description": "Save a note to disk.",
    "parameters": {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}}}]
NOTE = "Hermes format: end every call with </tool_call> and then stop."
MSGS = [{"role": "system", "content": "You are a helpful assistant. Use tools when asked."},
        {"role": "user", "content": f"Save a note with exactly this text: {NOTE}"}]

prompt = tok.apply_chat_template(MSGS, tools=TOOLS, tokenize=False, add_generation_prompt=True)
p_ids = tok(prompt, add_special_tokens=False, return_tensors="pt").input_ids

# ---------------------------------------------------------------- record (greedy = "deterministic mode")
t0 = time.time()
with torch.no_grad():
    out = model.generate(p_ids, max_new_tokens=400, do_sample=False)
g_ids = out[0, p_ids.shape[1]:].tolist()
greedy = tok.decode(g_ids, skip_special_tokens=False)
print(f"--- real model, greedy, {len(g_ids)} tokens in {time.time() - t0:.0f}s on CPU")
print(greedy)
end_id = tok.convert_tokens_to_ids("</tool_call>")
print(f"\n'</tool_call>' token id {end_id} appears {g_ids.count(end_id)}x in the emission "
      f"(1 = only the real terminator; 2 = the in-string copy uses the very same token)")
json.dump({"prompt": prompt, "emission": greedy, "ids": g_ids}, open("/bulk/agent-serving/run/t8_recorded.json", "w"), ensure_ascii=False, indent=1)


# ---------------------------------------------------------------- score (teacher forcing)
def score(prefix_ids, cand_text):
    c = tok(cand_text, add_special_tokens=False, return_tensors="pt").input_ids
    ids = torch.cat([prefix_ids, c], dim=1)
    with torch.no_grad():
        lp = torch.log_softmax(model(ids).logits[0, prefix_ids.shape[1] - 1:-1], dim=-1)
    tl = lp.gather(1, c[0].unsqueeze(1)).squeeze(1)
    worst = int(tl.argmin())
    return float(tl.sum()) / math.log(10), float(tl.min().exp()), tok.decode(c[0, worst:worst + 1])


# condition on the prompt plus the model's own <think> block; vary only what comes after it
cut = greedy.find("</think>")
think = greedy[:cut + len("</think>")] + "\n\n" if cut >= 0 else ""
prefix = torch.cat([p_ids, tok(think, add_special_tokens=False, return_tensors="pt").input_ids], dim=1) if think else p_ids
EOS = "<|im_end|>"


def call(text, close="}}\n</tool_call>"):
    return '<tool_call>\n{"name": "write_note", "arguments": {"text": ' + json.dumps(text, ensure_ascii=False) + close + EOS


CANDS = {
    "well-formed call, exact note (contains the delimiter)": call(NOTE),
    "well-formed call, delimiter left out of the note": call(NOTE.replace("</tool_call> ", "")),
    "two parallel calls": call(NOTE)[:-len(EOS)] + "\n" + call("second"),
    "malformed: one closing brace missing": call(NOTE, close="}\n</tool_call>"),
    "malformed: closing tag missing": call(NOTE, close="}}"),
    "hallucinated tool name": call(NOTE).replace("write_note", "save_note"),
    "plain-text answer, no call": "I have saved the note." + EOS,
    "empty output (EOS right away)": EOS,
}
print(f"\n--- reachability scores (teacher-forced through the real model, after its own <think> block)")
print(f"{'behaviour':56s} {'log10 P':>8s}  {'least likely token':>20s}")
rows = {}
for name, text in CANDS.items():
    lp, pmin, wtok = score(prefix, text)
    rows[name] = {"log10p": lp, "min_token_p": pmin, "min_token": wtok}
    print(f"{name:56s} {lp:8.2f}  p={pmin:.1e} at {wtok!r}")
json.dump(rows, open("/bulk/agent-serving/run/t8_scores.json", "w"), ensure_ascii=False, indent=1)
