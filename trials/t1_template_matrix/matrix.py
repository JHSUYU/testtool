"""T1: history-shape x chat-template acceptance/delivery matrix.

For every (template, history shape) we render the prompt exactly the way an
HF-template based frontend does and classify the outcome:
  REJECT  - the template raised (the server would answer 4xx/5xx)
  DROP    - rendered fine, but a planted canary never reached the prompt
            (the model silently never sees that piece of the history)
  OK      - every canary reached the prompt
The shapes are histories that agent runtimes really produce (compaction,
handoff, interrupt, sub-agent result injection, parallel tools, ...).
"""
import copy
import glob
import json
import os
import sys

from transformers.utils.chat_template_utils import _compile_jinja_template

TPL_DIR = "/bulk/agent-serving/templates"


def C(tag):
    return f"CANARY_{tag}_XQZ"


TOOLS = [
    {"type": "function", "function": {
        "name": "get_weather", "description": "Get weather. " + C("tooldesc"),
        "parameters": {"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]}}},
    {"type": "function", "function": {
        "name": "delegate", "description": "Delegate a task to a sub-agent.",
        "parameters": {"type": "object", "properties": {"task": {"type": "string"}}, "required": ["task"]}}},
]


def tc(i, name="get_weather", **args):
    return {"id": f"call_{i:05d}abcd"[:9] if False else f"call{i:05d}", "type": "function",
            "function": {"name": name, "arguments": args}}


def sys_(t="sys"): return {"role": "system", "content": "You are an agent. " + C(t)}
def usr(t): return {"role": "user", "content": "Question " + C(t)}
def asst(t): return {"role": "assistant", "content": "Answer " + C(t)}
def call(i, t, content=""): return {"role": "assistant", "content": content, "tool_calls": [tc(i, city=C(t))]}
def tool(i, t): return {"role": "tool", "tool_call_id": f"call{i:05d}", "name": "get_weather", "content": "Result " + C(t)}


SHAPES = {
    # --- the well-formed reference ---
    "00_baseline": [sys_(), usr("u1"), call(1, "a1"), tool(1, "t1"), asst("a2"), usr("u2")],
    # --- things a model itself emits and the framework echoes back next turn ---
    "01_text_plus_toolcall": [sys_(), usr("u1"), call(1, "a1", content="Let me check. " + C("pre")), tool(1, "t1")],
    "02_parallel_calls": [sys_(), usr("u1"),
                          {"role": "assistant", "content": "", "tool_calls": [tc(1, city=C("a1")), tc(2, city=C("a2"))]},
                          tool(1, "t1"), tool(2, "t2")],
    "03_reasoning_content": [sys_(), usr("u1"), {**call(1, "a1"), "reasoning_content": "think " + C("r1")}, tool(1, "t1")],
    "04_reasoning_field": [sys_(), usr("u1"), {**call(1, "a1"), "reasoning": "think " + C("r1")}, tool(1, "t1")],
    "05_content_none": [sys_(), usr("u1"), {**call(1, "a1"), "content": None}, tool(1, "t1")],
    "06_args_json_string": [sys_(), usr("u1"),
                            {"role": "assistant", "content": "", "tool_calls": [
                                {"id": "call00001", "type": "function",
                                 "function": {"name": "get_weather", "arguments": json.dumps({"city": C("a1")})}}]},
                            tool(1, "t1")],
    "07_tool_content_parts": [sys_(), usr("u1"), call(1, "a1"),
                              {"role": "tool", "tool_call_id": "call00001", "content": [{"type": "text", "text": "Result " + C("t1")}]}],
    # --- produced by the agent runtime's own dynamics ---
    "10_system_mid": [sys_(), usr("u1"), asst("a1"), sys_("sys2"), usr("u2")],           # handoff / summary-as-system
    "11_two_system": [sys_(), sys_("sys2"), usr("u1")],                                   # sub-agent prompt + parent prompt
    "12_developer_role": [{"role": "developer", "content": "Rules " + C("dev")}, usr("u1")],
    "13_consecutive_user": [sys_(), usr("u1"), usr("u2")],                               # injected reminder / sub-agent result
    "14_consecutive_assistant": [sys_(), usr("u1"), asst("a1"), asst("a2"), usr("u2")],   # two agents speak in a row
    "15_orphan_tool_result": [sys_(), usr("u1"), tool(1, "t1"), asst("a2"), usr("u2")],   # compaction cut the call
    "16_dangling_tool_call": [sys_(), usr("u1"), call(1, "a1"), usr("u2")],              # interrupt before tool result
    "17_starts_with_assistant": [sys_(), asst("a1"), usr("u1")],                          # trimming cut the first user
    "18_starts_with_tool": [sys_(), tool(1, "t1"), asst("a1"), usr("u1")],                # trimming cut user+call
    "19_no_user_at_all": [sys_(), asst("a1")],                                            # sub-agent seeded with parent's reply
    "20_tool_then_user": [sys_(), usr("u1"), call(1, "a1"), tool(1, "t1"), usr("u2")],    # user interjects after tool
    "21_ends_with_assistant": [sys_(), usr("u1"), asst("a1")],                            # prefill / resume
    "22_partial_parallel": [sys_(), usr("u1"),
                            {"role": "assistant", "content": "", "tool_calls": [tc(1, city=C("a1")), tc(2, city=C("a2"))]},
                            tool(1, "t1"), usr("u2")],                                    # one parallel tool was cancelled
    "23_reordered_results": [sys_(), usr("u1"),
                             {"role": "assistant", "content": "", "tool_calls": [tc(1, city=C("a1")), tc(2, city=C("a2"))]},
                             tool(2, "t2"), tool(1, "t1")],                               # async tools finish out of order
    "24_long_tool_id": [sys_(), usr("u1"),
                        {"role": "assistant", "content": "", "tool_calls": [
                            {"id": "toolu_01ABCDEFGHIJKLMNOPQRSTUV", "type": "function",
                             "function": {"name": "get_weather", "arguments": {"city": C("a1")}}}]},
                        {"role": "tool", "tool_call_id": "toolu_01ABCDEFGHIJKLMNOPQRSTUV", "content": "Result " + C("t1")}],  # id minted by another provider
    "25_empty_assistant": [sys_(), usr("u1"), {"role": "assistant", "content": ""}, usr("u2")],  # empty reply kept in history
}

# canaries that are only expected when tools are passed
def expected(messages, with_tools):
    blob = json.dumps(messages)
    want = set()
    i = 0
    while True:
        i = blob.find("CANARY_", i)
        if i < 0:
            break
        j = blob.find("_XQZ", i)
        want.add(blob[i:j + 4])
        i = j
    if with_tools:
        want.add(C("tooldesc"))
    return want


def load():
    out = {}
    for d in sorted(glob.glob(os.path.join(TPL_DIR, "*__*"))):
        p = os.path.join(d, "chat_template.jinja")
        if not os.path.exists(p):
            continue
        meta = json.load(open(os.path.join(d, "meta.json")))
        out[meta["model"]] = (open(p).read(), meta)
    return out


def render(tpl, meta, messages, tools):
    t = _compile_jinja_template(tpl)
    kw = {k: (meta.get(k) or "") for k in ("bos_token", "eos_token", "pad_token", "unk_token")}
    return t.render(messages=copy.deepcopy(messages), tools=copy.deepcopy(tools),
                    add_generation_prompt=True, **kw)


def main():
    templates = load()
    results = {}
    for model, (tpl, meta) in templates.items():
        for sname, msgs in SHAPES.items():
            try:
                prompt = render(tpl, meta, msgs, TOOLS)
            except Exception as e:  # noqa
                results[(model, sname)] = ("REJECT", f"{type(e).__name__}: {str(e)[:110]}")
                continue
            want = expected(msgs, True)
            missing = sorted(c[7:-4] for c in want if c not in prompt)
            results[(model, sname)] = ("DROP", ",".join(missing)) if missing else ("OK", "")
    json.dump({f"{m}|{s}": v for (m, s), v in results.items()}, open("matrix.json", "w"), indent=1)
    models = list(templates)
    sym = {"OK": ".", "DROP": "D", "REJECT": "X"}
    w = max(len(m) for m in models)
    snames = list(SHAPES)
    print(" " * w, " ".join(s[:2] for s in snames))
    for m in models:
        print(m.ljust(w), "  ".join(sym[results[(m, s)][0]] for s in snames))
    print()
    for s in snames:
        r = [results[(m, s)][0] for m in models]
        print(f"{s:28s} OK={r.count('OK'):2d} DROP={r.count('DROP'):2d} REJECT={r.count('REJECT'):2d}")
    if "-v" in sys.argv:
        for (m, s), (k, d) in results.items():
            if k != "OK":
                print(f"{k:6s} {m:45s} {s:26s} {d}")


if __name__ == "__main__":
    main()
