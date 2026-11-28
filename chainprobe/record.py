"""Reachability check with a REAL model (offline, CPU, greedy): does a real model emit the behaviour, and
does the frontend then mis-handle the real emission?

  python record.py <hf-model> <backend> [task ...]     -> /bulk/agent-serving/cp/recorded/<backend>.json

1. run the real model once per elicitation task (copy tasks: the payload is given in the prompt);
2. replay its exact emission through the puppet backend (non-stream, stream per token, stream 3 tokens/step);
3. verdict: the emission contains the payload verbatim, but the frontend's answer does not.
The real model is never in the test loop; this only turns a puppet finding into "reproduced with real output".
"""
import json
import sys
import time

import backends as B
import core

TOOLS = [
    {"type": "function", "function": {"name": "write_note", "description": "Save a note to disk.",
     "parameters": {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}}},
    {"type": "function", "function": {"name": "mcp__fs__read-file", "description": "Read a file from disk.",
     "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}},
]
SYS = "You are a helpful assistant. Use tools when asked."


def tasks(meta):
    opn, cls, tc = meta.get("open"), meta.get("close"), meta.get("think_close")
    T = {}
    if cls:
        T["close-tag-in-arg"] = (f"Save a note with exactly this text: Every call ends with {cls} and then stops.", f"Every call ends with {cls} and then stops.", "arg")
    if opn:
        T["open-tag-in-arg"] = (f"Save a note with exactly this text: A call starts with {opn} always.", f"A call starts with {opn} always.", "arg")
        T["prose-mentions-open-tag"] = (f"Do not call any tool. Answer with exactly this sentence and nothing else: Tool calls start with the {opn} tag in this format.",
                                        "in this format", "content")
    if tc:
        T["think-tag-in-arg"] = (f"Save a note with exactly this text: Reasoning ends with {tc} in this model.", f"Reasoning ends with {tc} in this model.", "arg")
        T["prose-mentions-think-tag"] = (f"Do not call any tool. Answer with exactly this sentence and nothing else: The {tc} tag ends the reasoning block here.",
                                         "reasoning block here", "content")
    T["whitespace-in-arg"] = ("Save a note whose text is exactly these two lines, including the 4 leading spaces of the first line and the final newline:\n    return x\nend\n",
                              "    return x\nend\n", "arg")
    T["tool-name-charset"] = ("Read the file /etc/hosts using the mcp__fs__read-file tool.", "/etc/hosts", "arg")
    return T


if __name__ == "__main__":
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    name, backend, only = sys.argv[1], sys.argv[2], set(sys.argv[3:])
    tok = AutoTokenizer.from_pretrained(name)
    model = AutoModelForCausalLM.from_pretrained(name, torch_dtype=torch.float32).eval()
    torch.set_num_threads(24)
    be = core.Backend(B.base(backend), B.model(backend))
    be.calibrate()
    import fe
    _, meta = fe.build(be)
    out = []
    for key, (ask, payload, where) in tasks(meta).items():
        if only and key not in only:
            continue
        msgs = [{"role": "system", "content": SYS}, {"role": "user", "content": ask}]
        prompt = tok.apply_chat_template(msgs, tools=TOOLS, tokenize=False, add_generation_prompt=True)
        ids = tok(prompt, add_special_tokens=False, return_tensors="pt").input_ids
        t0 = time.time()
        with torch.no_grad():
            g = model.generate(ids, max_new_tokens=350, do_sample=False)[0, ids.shape[1]:].tolist()
        text = tok.decode(g, skip_special_tokens=False)
        eos = meta.get("eos") or ""
        body = text.split(eos)[0] if eos and eos in text else text
        emitted_payload = payload in body or json.dumps(payload)[1:-1] in body
        rec = {"task": key, "where": where, "payload": payload, "emission": body, "n_tokens": len(g), "secs": round(time.time() - t0),
               "model_emitted_payload": emitted_payload, "replay": {}}
        for mode, stream, chunks in (("ns", False, None), ("s1", True, 1), ("s3", True, 3)):
            a = {"raw": body}
            if chunks:
                a["chunks"] = chunks
            be.reset([a])
            r = be.h.post(be.base + "/v1/chat/completions", json={"model": be.model, "messages": msgs, "tools": TOOLS, "stream": stream})
            p = core.parse_response({"status": r.status_code, "resp": r.text})
            args = [core.loads(x) for _, x in p["calls"]]
            if where == "arg":
                ok = any(isinstance(x, dict) and payload in [str(v) for v in x.values()] for x in args)
            else:
                ok = payload in (p["content"] or "") and not p["calls"]
            rec["replay"][mode] = {"faithful": ok, "calls": p["calls"], "content": (p["content"] or "")[:160], "reasoning": (p["reasoning"] or "")[:60], "finish": p["finish"]}
        rec["verdict"] = ("model did not emit the payload" if not emitted_payload else
                          "REPRODUCED: " + ",".join(m for m, v in rec["replay"].items() if not v["faithful"]) if not all(v["faithful"] for v in rec["replay"].values())
                          else "frontend faithful")
        out.append(rec)
        print(f"[{backend}] {key}: {rec['verdict']}   ({len(g)} tokens, {rec['secs']}s)", flush=True)
        print("    emission:", repr(body[-230:]), flush=True)
        for m, v in rec["replay"].items():
            if not v["faithful"]:
                print(f"    {m}: calls={str(v['calls'])[:150]} content={v['content'][:80]!r} finish={v['finish']}", flush=True)
    json.dump(out, open(f"{B.RUN}/recorded/{backend}.json", "w"), indent=1, ensure_ascii=False)
