"""T4: dynamic delegation moves a history across backends.

Agent A runs on backend A (Qwen3 template).  At run time it hands the task to
agent B on backend B (another model family behind the same kind of server), or
the gateway falls back from A to B.  B's first request carries a history that
was written under A's rules.  We look at B's model boundary:
  - was the request accepted at all?
  - did everything A learned (tool results, user question) reach B's model?
"""
import asyncio
import copy
import json
import sys

import httpx

import chains as CH

A = ("http://localhost:18000", "Qwen/Qwen3-8B")
BACKENDS_B = {
    "qwen3 (same family)": ("http://localhost:18000", "Qwen/Qwen3-8B"),
    "llama-3.3": ("http://localhost:18001", "unsloth/Llama-3.3-70B-Instruct"),
    "gemma-4": ("http://localhost:18002", "unsloth/gemma-4-12b-it"),
}
C = CH.C

A_PARALLEL = {"reasoning": "two cities " + C("thinkA"), "content": "",
              "tool_calls": [{"name": "get_weather", "arguments": {"city": "Paris"}},
                             {"name": "get_weather", "arguments": {"city": "Tokyo"}}]}
A_SINGLE = {"reasoning": "one city " + C("thinkA"), "content": "",
            "tool_calls": [{"name": "get_weather", "arguments": {"city": "Paris"}}]}
A_HANDOFF = {"content": "", "tool_calls": [{"name": "transfer_to_specialist", "arguments": {}}]}
B_FINAL = {"content": "specialist says ok " + C("finalB")}


def script(base, actions):
    httpx.post(base + "/puppet/reset")
    httpx.post(base + "/puppet/script", json={"rules": [{"match": None, "actions": copy.deepcopy(actions)}]})


def trace(base):
    return httpx.get(base + "/puppet/trace", timeout=60).json()


def short(e):
    return f"{type(e).__name__}: {str(e)[:230]}".replace("\n", " ")


def handoff(bname, a_first):
    """OpenAI Agents SDK: triage(A) --handoff--> specialist(B)."""
    from agents import (Agent, OpenAIChatCompletionsModel, Runner, function_tool, set_tracing_disabled)
    from openai import AsyncOpenAI
    set_tracing_disabled(True)
    bbase, bmodel = BACKENDS_B[bname]

    @function_tool(description_override="Get weather.")
    def get_weather(city: str) -> str:
        return CH.run_tool("get_weather", {"city": city})

    def mdl(base, model):
        return OpenAIChatCompletionsModel(model=model, openai_client=AsyncOpenAI(base_url=base + "/v1", api_key="x", max_retries=0))

    specialist = Agent(name="specialist", instructions="You are the specialist. " + C("sysB"),
                       tools=[get_weather], model=mdl(bbase, bmodel))
    triage = Agent(name="triage", instructions="You are triage. " + C("sysA"), tools=[get_weather],
                   handoffs=[specialist], model=mdl(*A))
    same = bbase == A[0]
    if same:
        script(A[0], [a_first, A_HANDOFF, B_FINAL])
    else:
        script(A[0], [a_first, A_HANDOFF])
        script(bbase, [B_FINAL])
    try:
        out = asyncio.run(Runner.run(triage, "Compare them. " + C("user"))).final_output
        err = None
    except Exception as e:  # noqa
        out, err = None, short(e)
    tb = trace(bbase)
    bprompt = tb[-1]["prompt_text"] if (tb and (not same or len(tb) >= 3)) else None
    return out, err, bprompt


def fallback(bname, a_first):
    """LiteLLM Router: primary A dies mid-conversation -> fallback to B with A's history."""
    import litellm
    from litellm import Router
    litellm.suppress_debug_info = True
    bbase, bmodel = BACKENDS_B[bname]
    router = Router(model_list=[
        {"model_name": "primary", "litellm_params": {"model": "hosted_vllm/" + A[1], "api_base": A[0] + "/v1", "api_key": "x"}},
        {"model_name": "backup", "litellm_params": {"model": "hosted_vllm/" + bmodel, "api_base": bbase + "/v1", "api_key": "x"}},
    ], fallbacks=[{"primary": ["backup"]}], num_retries=0)
    same = bbase == A[0]
    dying = {"content": "x", "error_after": 1}
    if same:
        script(A[0], [a_first, dying, B_FINAL])
    else:
        script(A[0], [a_first, dying])
        script(bbase, [B_FINAL])
    tools = [{"type": "function", "function": {"name": "get_weather", "description": "Get weather.",
                                               "parameters": {"type": "object", "properties": {"city": {"type": "string"}}}}}]
    msgs = [{"role": "system", "content": "You are an agent. " + C("sysA")},
            {"role": "user", "content": "Compare them. " + C("user")}]
    out = err = None
    try:
        for _ in range(5):
            r = router.completion(model="primary", messages=msgs, tools=tools)
            m = r.choices[0].message
            msgs.append(m.model_dump(exclude_none=True))
            if not m.tool_calls:
                out = m.content
                break
            for t in m.tool_calls:
                msgs.append({"role": "tool", "tool_call_id": t.id, "content": CH.run_tool(t.function.name, t.function.arguments)})
    except Exception as e:  # noqa
        err = short(e)
    tb = trace(bbase)
    bprompt = tb[-1]["prompt_text"] if (tb and (not same or len(tb) >= 3)) else None
    return out, err, bprompt


def judge(a_first, bprompt):
    want = {"user": C("user"), "tool:Paris": C("tool_Paris")}
    if len(a_first["tool_calls"]) > 1:
        want["tool:Tokyo"] = C("tool_Tokyo")
    return [k for k, v in want.items() if v not in bprompt]


if __name__ == "__main__":
    res = {}
    for mech_name, mech in (("handoff(Agents SDK)", handoff), ("fallback(LiteLLM Router)", fallback)):
        for aname, a_first in (("single-call", A_SINGLE), ("parallel-calls", A_PARALLEL)):
            for bname in BACKENDS_B:
                out, err, bprompt = mech(bname, a_first)
                if bprompt is None:
                    verdict = "B NEVER SAW A VALID REQUEST"
                    miss = None
                else:
                    miss = judge(a_first, bprompt)
                    verdict = "delivered" if not miss else f"SILENTLY MISSING at B's model: {miss}"
                ok = "ok " if (out and C("finalB") in out) else "FAIL"
                print(f"{mech_name:25s} A-history={aname:14s} B={bname:20s} run={ok} {verdict}"
                      + (f"\n{'':10s}error: {err}" if err else ""), flush=True)
                res[f"{mech_name}|{aname}|{bname}"] = {"out": out, "err": err, "missing": miss, "bprompt": bprompt}
    json.dump(res, open("/bulk/agent-serving/run/t4_results.json", "w"), ensure_ascii=False, indent=1)
