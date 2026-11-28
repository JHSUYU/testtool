"""Confirmation with REAL model output (offline, CPU, greedy).

  python realcheck.py <hf-model> <backend> [<backend> ...]   -> /bulk/agent-serving/cp/real/<backend>.json

For each elicitation task the real model generates once.  Its exact emission is then replayed through the
frontend of every listed backend (same output format) and checked with relations that need NO hand-written truth:
  K  every stream chunking gives the same result as non-stream
  X  no truncated prefix yields a tool call with valid-JSON arguments that the full output does not contain
and, for copy tasks, with the payload given in the prompt:
  T  the payload the model wrote is the payload the frontend returns
"""
import json
import os
import sys
import time

import backends as B
import core
import fe

TOOLS = fe.TOOLS + [{"type": "function", "function": {"name": "write_note", "description": "Save a note to disk.",
                     "parameters": {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}}}]
SYS = "You are a helpful assistant. Use tools when asked."
CHUNKS = dict(fe.CHUNKINGS + [(f"sr{i}", fe.rand_chunks(i)) for i in (1, 2, 3)])


def tasks(meta):
    opn, cls, tc = meta.get("open"), meta.get("close"), meta.get("think_close")
    T = {"plain-call": ("What is the weather in Paris? Use the get_weather tool.", None, None),
         "parallel-calls": ("Get the weather for Paris and for Tokyo. Call get_weather once per city, both calls in the same turn.", None, None),
         "zero-arg": ("Call the ping tool now.", None, None),
         "typed-args": ("Use the lookup tool with query \"cats\", limit 3, exact true and filters {\"lang\": \"en\", \"min\": 1.5}.", None, None),
         "text-plus-call": ("First write one short sentence saying what you will do, then in the same turn call get_weather for Oslo.", None, None),
         "tool-name-charset": ("Read the file /etc/hosts using the mcp__fs__read-file tool.", "/etc/hosts", "arg"),
         "code-payload": ("Use the edit tool on path a.py: replace old_string `print(\"a\\n\")` with new_string `print(f\"{x!r}\\\\n\")  # 100%`.", None, None),
         "whitespace-in-arg": ("Save a note whose text is exactly these two lines, including the 4 leading spaces of the first line and the final newline:\n    return x\nend\n",
                               "    return x\nend\n", "arg")}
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
    return T


def view(p):
    return {"calls": [(n, core.loads(a)) for n, a in p["calls"]], "content": (p["content"] or "").strip(), "finish": p["finish"], "status": p["status"]}


def ask(be, msgs, action, stream):
    be.reset([action])
    r = be.h.post(be.base + "/v1/chat/completions", json={"model": be.model, "messages": msgs, "tools": TOOLS, "stream": stream})
    return core.parse_response({"status": r.status_code, "resp": r.text})


if __name__ == "__main__":
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    name, names = sys.argv[1], sys.argv[2:]
    tok = AutoTokenizer.from_pretrained(name, trust_remote_code=True)
    model = AutoModelForCausalLM.from_pretrained(name, dtype=torch.float32, trust_remote_code=True).eval()
    torch.set_num_threads(int(os.environ.get("THREADS", "20")))
    bes = {}
    for n in names:
        be = core.Backend(B.base(n), B.model(n))
        be.calibrate()
        bes[n] = (be, fe.build(be)[1])
    meta0 = bes[names[0]][1]
    os.makedirs(B.RUN + "/real", exist_ok=True)
    results = {n: [] for n in names}
    for key, (q, payload, where) in tasks(meta0).items():
        msgs = [{"role": "system", "content": SYS}, {"role": "user", "content": q}]
        try:
            prompt = tok.apply_chat_template(msgs, tools=TOOLS, tokenize=False, add_generation_prompt=True)
        except Exception as e:  # noqa
            print(f"[{name}] {key}: template refused the request: {str(e)[:100]}", flush=True)
            continue
        ids = tok(prompt, add_special_tokens=False, return_tensors="pt").input_ids
        t0 = time.time()
        with torch.no_grad():
            g = model.generate(ids, max_new_tokens=int(os.environ.get("MAXNEW", "320")), do_sample=False)[0, ids.shape[1]:].tolist()
        text = tok.decode(g, skip_special_tokens=False)
        secs = round(time.time() - t0)
        for n, (be, meta) in bes.items():
            eos = meta.get("eos") or ""
            body = text
            for stop in [eos] + [t for t in (tok.eos_token, "<|im_end|>", "<|eot_id|>", "<|end_of_text|>", "<|endoftext|>") if t]:
                if stop and stop in body:
                    body = body.split(stop)[0]
            if not body.strip():
                continue
            ref = view(ask(be, msgs, {"raw": body}, False))
            rec = {"task": key, "model": name, "emission": body, "secs": secs, "ref": ref, "K": {}, "X": [], "T": None}
            for m, ch in CHUNKS.items():
                v = view(ask(be, msgs, {"raw": body, "chunks": ch}, True))
                if v["calls"] != ref["calls"] or v["content"] != ref["content"] or v["status"] != 200:
                    rec["K"][m] = v
            n_tok = be.trace()[-1]["n_emit"] - 1
            if ref["calls"]:
                cuts = range(1, n_tok) if n_tok <= 120 else sorted(set(list(range(1, n_tok, 3)) + list(range(n_tok - 15, n_tok))))
                for cut in cuts:
                    for m, stream in (("ns", False), ("s1", True)):
                        p = ask(be, msgs, {"raw": body, "truncate": cut}, stream)
                        em = be.trace()[-1]["emitted_text"]
                        for cn, ca in [(a, core.loads(b)) for a, b in p["calls"]]:
                            if not isinstance(ca, tuple) and (cn, ca) not in ref["calls"]:
                                rec["X"].append({"cut": cut, "of": n_tok, "mode": m, "call": [cn, ca], "finish": p["finish"], "tail": em[-60:]})
            if payload:
                wrote = payload in body or json.dumps(payload)[1:-1] in body
                if where == "arg":
                    ok = any(isinstance(a, dict) and payload in [str(v) for v in a.values()] for _, a in ref["calls"])
                else:
                    ok = payload in ref["content"] and not ref["calls"]
                rec["T"] = {"model_wrote_payload": wrote, "frontend_faithful_nonstream": ok,
                            "stream_faithful": not rec["K"] if ok else None}
            results[n].append(rec)
            flags = []
            if rec["K"]:
                flags.append(f"K: stream differs under {sorted(rec['K'])}")
            if rec["X"]:
                flags.append(f"X: {len(rec['X'])} truncated prefixes return a call that the full output does not contain, e.g. {rec['X'][0]['call']} at {rec['X'][0]['cut']}/{rec['X'][0]['of']} ({rec['X'][0]['mode']})")
            if rec["T"] and rec["T"]["model_wrote_payload"] and not ok:
                flags.append("T: payload written by the model is not what the frontend returns")
            if rec["T"] and not rec["T"]["model_wrote_payload"]:
                flags.append("(model did not write the payload)")
            print(f"[{n} <- {name}] {key} ({len(g)} tok, {secs}s): calls={str(ref['calls'])[:110]} | " + ("; ".join(flags) or "clean"), flush=True)
            json.dump(results[n], open(f"{B.RUN}/real/{n}__{name.split('/')[-1]}.json", "w"), indent=1, ensure_ascii=False)
