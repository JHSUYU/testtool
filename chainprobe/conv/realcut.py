"""Reproduce the token-limit findings with the output of a REAL model.

The puppet scripts what a model says.  For the family of findings that start with "the model's output is cut by the
token limit inside a tool call", this module replaces the script by what a real model emits for the very prompt that
the client and the frontend produced, cut where a real token limit would cut it:

  capture   (in the client's interpreter)  run one user turn that asks for a tool call, record the prompt token ids of the
            first model call                                           -> realcut/prompts/<hash>.json
  generate  (in /bulk/agent-serving/venv)  greedy generation with the real weights on exactly those ids
                                                                       -> realcut/outputs/<hash>.json
  replay    (in the client's interpreter)  run the conversation again; the first model call emits the real output,
            truncated after n tokens (finish_reason=length), n chosen inside the call's arguments; then check
                                                                       -> realcut/results.jsonl

Greedy decoding is deterministic, so the first n tokens of the full output are exactly what a server with these weights
returns for max_tokens=n.  A replay counts only if the tokens the puppet emitted equal the real ones.

  python -m conv.realcut capture|replay <clients,comma> [--stream]
  python -m conv.realcut generate
  python -m conv.realcut report
"""
import os as _os
_os.environ.setdefault("HF_HUB_OFFLINE", "1")          # weights are local; never fetch
import glob
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import backends as B  # noqa: E402

DIR = B.RUN + "/realcut"
REAL = {"gemma4": "unsloth/gemma-4-e2b-it", "hermes3": "NousResearch/Hermes-3-Llama-3.2-3B", "lfm2": "LiquidAI/LFM2-1.2B",
        "granite4": "ibm-granite/granite-4.0-micro", "qwen3": "Qwen/Qwen3-0.6B"}
Q = "Call the get_weather tool for the city Tokyo. CANARY_u1_XQZ"


def key(client, backend, stream):
    return f"{client}__{backend}__{'s' if stream else 'n'}"


def capture(clients, stream):
    from . import common as M, run as R, scenarios as SC
    os.makedirs(DIR + "/prompts", exist_ok=True)
    for client in clients:
        for be in REAL:
            held = R.lock([be])
            try:
                P = R.Side(be)
                turns = [{"q": Q, "C": [], "P": [SC.fin("probe")]}]
                R.conversation(client, "single", "real-capture", turns, P, P, stream, False)
                tr = [t for t in P.be.trace() if not t.get("ref")]
                if not tr:
                    print("no model call", client, be, flush=True)
                    continue
                ids = tr[0]["prompt_ids"]
                h = hashlib.md5(json.dumps([be, ids]).encode()).hexdigest()
                json.dump({"backend": be, "ids": ids, "hash": h}, open(f"{DIR}/prompts/{h}.json", "w"))
                json.dump({"hash": h}, open(f"{DIR}/prompts/{key(client, be, stream)}.ref", "w"))
                print("captured", client, be, len(ids), "prompt tokens", flush=True)
            except Exception as e:  # noqa
                print("capture failed", client, be, type(e).__name__, str(e)[:120], flush=True)
            finally:
                for h_ in held:
                    h_.close()


def generate(only=None):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    os.environ.setdefault("HF_HOME", B.HF)
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.makedirs(DIR + "/outputs", exist_ok=True)
    todo = {}
    for f in glob.glob(DIR + "/prompts/*.json"):
        d = json.load(open(f))
        if not os.path.exists(f"{DIR}/outputs/{d['hash']}.json") and (only is None or d["backend"] == only):
            todo.setdefault(d["backend"], []).append(d)
    for be, items in todo.items():
        tok = AutoTokenizer.from_pretrained(REAL[be])
        model = AutoModelForCausalLM.from_pretrained(REAL[be], torch_dtype=torch.float32).eval()
        import re
        from transformers import StoppingCriteria, StoppingCriteriaList
        inside = re.compile(r"city\W{1,10}Tok\w{0,2}$")       # the output ends inside the value of the call's city argument

        class Stop(StoppingCriteria):
            def __init__(self, n0):
                self.n0, self.hit = n0, None

            def __call__(self, ids_, scores, **kw):
                k = ids_.shape[1] - self.n0
                if self.hit is None and inside.search(tok.decode(ids_[0, self.n0:], skip_special_tokens=False)):
                    self.hit = k
                return self.hit is not None and k >= self.hit + 4
        for d in items:
            ids = torch.tensor([d["ids"]])
            st = Stop(ids.shape[1])
            with torch.no_grad():
                g = model.generate(ids, max_new_tokens=260, do_sample=False, stopping_criteria=StoppingCriteriaList([st]))[0, ids.shape[1]:].tolist()
            n = st.hit
            json.dump({"hash": d["hash"], "backend": be, "model": REAL[be], "ids": g, "text": tok.decode(g, skip_special_tokens=False), "cut": n,
                       "cut_text": tok.decode(g[:n], skip_special_tokens=False) if n else None}, open(f"{DIR}/outputs/{d['hash']}.json", "w"))
            print(be, d["hash"][:8], "cut", n, repr(tok.decode(g[:n] if n else g[:40], skip_special_tokens=False))[-90:], flush=True)


def replay(clients, stream):
    from . import check as K, common as M, run as R, scenarios as SC
    out = open(DIR + "/results.jsonl", "a")
    for client in clients:
        for be in REAL:
            ref = f"{DIR}/prompts/{key(client, be, stream)}.ref"
            if not os.path.exists(ref):
                continue
            o = f"{DIR}/outputs/{json.load(open(ref))['hash']}.json"
            if not os.path.exists(o):
                continue
            g = json.load(open(o))
            res = {"client": client, "backend": be, "model": g["model"], "stream": stream, "cut": g["cut"], "real_cut_text": g["cut_text"]}
            if not g["cut"]:
                res["status"] = "real model did not call the tool"
                out.write(json.dumps(res, ensure_ascii=False) + "\n"); out.flush()
                continue
            held = R.lock([be])
            try:
                P = R.Side(be)
                real = {"raw": g["text"], "truncate": g["cut"], "content": "", "no_eos": True,
                        "tool_calls": [M.call("get_weather", city="Tokyo")]}       # tool_calls: what the cut output was going to be (for the checker)
                turns = [{"q": Q, "C": [], "fault": "truncation", "P": [real, SC.fin("f1")]},
                         {"q": "second " + M.C("u2"), "C": [], "P": [SC.tc(M.call("ping")), SC.fin("f2")]}]
                rec = R.conversation(client, "single", "real-truncated-call", turns, P, P, stream, False)
                first = next((t for t in P.be.trace() if not t.get("ref")), None)
                res["exact"] = bool(first) and first.get("emit_ids") == g["ids"][:g["cut"]] and first.get("prompt_ids") is not None
                res["same_prompt"] = bool(first) and hashlib.md5(json.dumps([be, first["prompt_ids"]]).encode()).hexdigest() == g["hash"]
                res["finish"] = first.get("finish") if first else None
                V = K.check(rec)
                res["kinds"] = sorted({v["kind"] for v in V if v["kind"].startswith(("act:", "fault:", "end:", "log:arguments", "log:tool-result", "wedged", "rejected"))})
                res["exec"] = rec["exec"]
                res["turns"] = [{"out": (t["out"] or "")[:80], "err": (t["err"] or "")[:120]} for t in rec["turns"]]
                res["status"] = "ok"
            except Exception as e:  # noqa
                res["status"] = f"replay failed: {type(e).__name__}: {str(e)[:120]}"
            finally:
                for h_ in held:
                    h_.close()
            out.write(json.dumps(res, ensure_ascii=False) + "\n"); out.flush()
            print(client, be, res.get("status"), "exact" if res.get("exact") and res.get("same_prompt") else "NOT-EXACT", res.get("kinds"), res.get("exec"), flush=True)


def report():
    rows = {}
    for l in open(DIR + "/results.jsonl"):
        r = json.loads(l)
        rows[(r["client"], r["backend"], r["stream"])] = r          # the last run of a combination wins
    ok = [r for r in rows.values() if r.get("status") == "ok" and r.get("exact") and r.get("same_prompt")]
    mech = {"act:executed-uncompleted-call": "a cut call was executed", "act:phantom-execution": "a cut call was executed",
            "fault:returned-as-answer": "the cut output was returned as the answer", "log:arguments-changed": "cut arguments were rewritten in history",
            "end:turn-raised": "a later turn failed in the client"}
    conf = {}
    for r in ok:
        for k in r["kinds"]:
            if k in mech:
                conf.setdefault((r["client"].split("@")[0], mech[k]), set()).add(r["backend"])
    summary = {"combinations": len(rows), "with_real_call": sum(1 for r in rows.values() if r.get("cut")), "exact_replays": len(ok),
               "clients": sorted({r["client"].split("@")[0] for r in ok}), "models": sorted({r["model"] for r in ok}),
               "honest": sorted({r["client"].split("@")[0] for r in ok} - {c for c, _ in conf}),
               "confirmed": [{"client": c, "what": m, "formats": sorted(b)} for (c, m), b in sorted(conf.items())]}
    json.dump(summary, open(B.RUN + "/conv_realcut.json", "w"), indent=1)
    print(json.dumps({k: v for k, v in summary.items() if k != "confirmed"}, indent=1))
    for c in summary["confirmed"]:
        print(f"  {c['client']:16s} {c['what']:44s} {','.join(c['formats'])}")


if __name__ == "__main__":
    cmd = sys.argv[1]
    stream = "--stream" in sys.argv
    if cmd in ("capture", "replay"):
        (capture if cmd == "capture" else replay)(sys.argv[2].split(","), stream)
    elif cmd == "generate":
        generate(sys.argv[2] if len(sys.argv) > 2 else None)
    else:
        report()
