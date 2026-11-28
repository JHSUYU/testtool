"""Reachability tier of in-band findings: is the backend's delimiter a control token the model rarely copies,
or ordinary text / a non-special added token (which real Qwen3 copies verbatim, see record.py)?

  python delims.py     -> /bulk/agent-serving/cp/delims.json, and the in-band candidates split by tier
"""
import glob
import json
import os

import backends as B

os.environ.setdefault("HF_HOME", B.HF)
os.environ.setdefault("HF_HUB_OFFLINE", "1")
from transformers import AutoTokenizer  # noqa: E402

INBAND = {"tool delimiter inside an argument": ("open", "close"), "tool delimiter in prose": ("open", "close"),
          "think delimiter after reasoning ended": ("think_close", "think_open")}


def kind(tok, text):
    if not text:
        return None
    ids = tok.encode(text, add_special_tokens=False)
    if len(ids) != 1:
        return "plain-text"                       # several ordinary tokens: the model writes it like any other text
    dec = getattr(tok, "added_tokens_decoder", {}) or {}
    special = ids[0] in set(getattr(tok, "all_special_ids", []) or []) or (ids[0] in dec and getattr(dec[ids[0]], "special", False))
    return "special-token" if special else "added-token"


out = {}
for fn in sorted(glob.glob(B.RUN + "/fe/*.jsonl")):
    L = open(fn).readline()
    if not L:
        continue
    m = json.loads(L)
    if not m["meta"].get("calibrated"):
        continue
    name = m["backend"]
    try:
        tok = AutoTokenizer.from_pretrained(B.model(name), trust_remote_code="--trust-remote-code" in B.ZOO[name][4])
        out[name] = {k: kind(tok, m["meta"].get(k)) for k in ("open", "close", "think_open", "think_close")}
        out[name]["markers"] = {k: m["meta"].get(k) for k in ("open", "close", "think_open", "think_close")}
    except Exception as e:  # noqa
        out[name] = {"error": f"{type(e).__name__}: {str(e)[:80]}"}
json.dump(out, open(B.RUN + "/delims.json", "w"), indent=1, ensure_ascii=False)

cons = json.load(open(B.RUN + "/fe_bugs_conservative.json"))
tiers = {rc: {"likely (text or non-special token)": 0, "unconfirmed (special control token)": 0, "unknown": 0} for rc in INBAND}
for c in cons:
    if c["root_cause"] not in INBAND:
        continue
    ks = set()
    for b in c["backends"]:
        d = out.get(b, {})
        for f in INBAND[c["root_cause"]]:
            if d.get(f):
                ks.add(d[f])
    t = "unknown" if not ks else "likely (text or non-special token)" if ks & {"plain-text", "added-token"} else "unconfirmed (special control token)"
    tiers[c["root_cause"]][t] += 1
for rc, t in tiers.items():
    print(f"{rc:42s} {t}")
print("tokenizer load errors:", {k: v["error"] for k, v in out.items() if "error" in v})
