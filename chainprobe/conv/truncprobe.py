"""What does each backend return when the model's output is cut by the token limit inside a tool call?

Needed to attribute `act:executed-uncompleted-call`: if the server already returns a complete, valid call for the
cut emission, the client only ignores finish_reason=length; if the server returns partial arguments (or none) and the
tool still runs, the client completed the arguments itself.

  python -m conv.truncprobe   -> /bulk/agent-serving/cp/conv_truncprobe.json
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import backends as B  # noqa: E402

from . import common as M  # noqa: E402
from . import run as R  # noqa: E402

TOOLS = [{"type": "function", "function": {"name": "get_weather", "description": "weather", "parameters": {
    "type": "object", "properties": {"city": {"type": "string"}, "unit": {"type": "string"}}, "required": ["city"]}}}]
ACTIONS = {"lead": {"content": "", "tool_calls": [M.call("get_weather", city="Tokyo", unit="f")], "truncate_frac": 0.6},
           "helper": {"content": "", "tool_calls": [M.call("get_weather", city="c " + M.C("cq1"))], "truncate_frac": 0.6}}


def valid(s):
    try:
        json.loads(s)
        return True
    except Exception:  # noqa
        return False


def ask(S, stream):
    body = {"model": S.model, "messages": [{"role": "user", "content": "hi"}], "tools": TOOLS, "stream": stream}
    if not stream:
        r = S.h.post(S.base + "/v1/chat/completions", json=body)
        if r.status_code >= 400:
            return {"status": r.status_code}
        c = r.json()["choices"][0]
        calls = [(t["function"]["name"], t["function"]["arguments"]) for t in c["message"].get("tool_calls") or []]
        return {"finish": c.get("finish_reason"), "calls": calls, "content": (c["message"].get("content") or "")[:80]}
    name, args, content, finish = {}, {}, "", None
    with S.h.stream("POST", S.base + "/v1/chat/completions", json=body) as r:
        if r.status_code >= 400:
            return {"status": r.status_code}
        for line in r.iter_lines():
            if not line.startswith("data: ") or line.endswith("[DONE]"):
                continue
            d = json.loads(line[6:])
            for c in d.get("choices") or []:
                finish = c.get("finish_reason") or finish
                dl = c.get("delta") or {}
                content += dl.get("content") or ""
                for t in dl.get("tool_calls") or []:
                    i = t.get("index", 0)
                    f = t.get("function") or {}
                    name[i] = name.get(i, "") + (f.get("name") or "")
                    args[i] = args.get(i, "") + (f.get("arguments") or "")
    return {"finish": finish, "calls": [(name[i], args.get(i, "")) for i in sorted(name)], "content": content[:80]}


def main():
    out = {}
    for n in [n for n in B.ZOO if B.alive(n)]:
        held = R.lock([n])
        S = R.Side(n)
        if not S.cal:
            continue
        out[n] = {}
        for which, act in ACTIONS.items():
            for stream in (False, True):
                S.reset()
                S.script([{"match": None, "actions": [S.fit(act)]}])
                try:
                    res = ask(S, stream)
                except Exception as e:  # noqa
                    res = {"error": type(e).__name__}
                tr = [t for t in S.be.trace() if not t.get("ref")]
                res["emitted"] = (tr[-1].get("emitted_text") or "")[-70:] if tr else None
                res["returns_call"] = bool(res.get("calls"))
                res["valid_args"] = bool(res.get("calls")) and all(valid(a) for _, a in res["calls"])
                out[n][which + ("/s" if stream else "/n")] = res
        for h in held:
            h.close()
        print(n, {k: (v.get("finish"), v["returns_call"], v["valid_args"], [a for _, a in v.get("calls") or []]) for k, v in out[n].items()}, flush=True)
    json.dump(out, open(B.RUN + "/conv_truncprobe.json", "w"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
