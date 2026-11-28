"""T5: "the model is the scheduler" - enumerate what the model could do, turn by turn,
and run every schedule through real chains with model-free oracles.

The puppet makes the model's behaviour an enumerable input.  Here: every sequence of
two step-types from a 7-letter alphabet, then a final answer, on 5 chains.
Oracles (all checked against ground truth the puppet knows: what the model emitted):
  O1 append-only   next prompt = previous prompt + what the model emitted
  O2 delivery      user/tool-result canaries reach the next prompt
  O4 fidelity      every tool call the agent EXECUTED is one the model completely emitted
  O5 no-laundering if the run "succeeds", the caller got the model's real final answer
  O6 liveness      no exception / no runaway loop
"""
import asyncio
import copy
import itertools
import json
import collections
import sys
import time

import httpx

import chains as CH

base = "http://localhost:18000"
CH.MODEL = MODEL = "Qwen/Qwen3-8B"
C = CH.C
EXEC = []

ALPHABET = {
    "C": {"content": "", "tool_calls": [{"name": "get_weather", "arguments": {"city": "Paris"}}]},
    "P": {"content": "", "tool_calls": [{"name": "get_weather", "arguments": {"city": "Paris"}},
                                         {"name": "get_weather", "arguments": {"city": "Tokyo", "unit": "f"}}]},
    "R": {"reasoning": "plan " + C("think"), "content": "Checking. " + C("pre"),
          "tool_calls": [{"name": "get_weather", "arguments": {"city": "Oslo"}}]},
    "M": {"content": "", "tool_calls": [{"name": "get_weather", "arguments": {"city": "A </tool_call> B\n\"q\" 北京"}}]},
    "X": {"content": "", "tool_calls": [{"name": "get_weather", "arguments": {"city": "Paris", "unit": "f"}}], "truncate": 19},
    "E": {"raw": ""},
    "T": {"content": "final " + C("final")},
}
FINAL = ALPHABET["T"]


def tool_impl(city, unit="c"):
    EXEC.append({"city": city, "unit": unit})
    return CH.run_tool("get_weather", {"city": city})


def mk_reference():
    from openai import OpenAI
    c = OpenAI(base_url=base + "/v1", api_key="x", max_retries=0)
    tools = [{"type": "function", "function": CH.TOOL_SPEC}]

    def run(q):
        msgs = [{"role": "system", "content": CH.SYSTEM}, {"role": "user", "content": q}]
        for _ in range(8):
            m = c.chat.completions.create(model=MODEL, messages=msgs, tools=tools).choices[0].message
            msgs.append(m.model_dump(exclude_none=True))
            if not m.tool_calls:
                return m.content
            for t in m.tool_calls:
                try:
                    out = tool_impl(**json.loads(t.function.arguments))
                except Exception as e:  # noqa
                    out = f"error: {e}"
                msgs.append({"role": "tool", "tool_call_id": t.id, "content": out})
    return run


def mk_langgraph(stream):
    from langchain_core.tools import tool
    from langchain_openai import ChatOpenAI
    from langgraph.prebuilt import create_react_agent

    @tool(description=CH.TOOL_SPEC["description"])
    def get_weather(city: str, unit: str = "c") -> str:
        return tool_impl(city, unit)

    agent = create_react_agent(ChatOpenAI(model=MODEL, base_url=base + "/v1", api_key="x", streaming=stream, max_retries=0),
                               [get_weather], prompt=CH.SYSTEM)
    return lambda q: agent.invoke({"messages": [("user", q)]}, {"recursion_limit": 20})["messages"][-1].content


def mk_sdk(stream):
    from agents import Agent, OpenAIChatCompletionsModel, Runner, function_tool, set_tracing_disabled
    from openai import AsyncOpenAI
    set_tracing_disabled(True)

    @function_tool(description_override=CH.TOOL_SPEC["description"])
    def get_weather(city: str, unit: str = "c") -> str:
        return tool_impl(city, unit)

    loop = asyncio.new_event_loop()
    agent = Agent(name="w", instructions=CH.SYSTEM, tools=[get_weather],
                  model=OpenAIChatCompletionsModel(model=MODEL, openai_client=AsyncOpenAI(base_url=base + "/v1", api_key="x", max_retries=0)))

    def run(q):
        async def go():
            if stream:
                r = Runner.run_streamed(agent, q, max_turns=8)
                async for _ in r.stream_events():
                    pass
                return r.final_output
            return (await Runner.run(agent, q, max_turns=8)).final_output
        return loop.run_until_complete(go())
    return run


CHAINS = {"reference-loop": mk_reference, "langgraph": lambda: mk_langgraph(False), "langgraph-stream": lambda: mk_langgraph(True),
          "agents-sdk": lambda: mk_sdk(False), "agents-sdk-stream": lambda: mk_sdk(True)}


def first_diff(a, b):
    n = 0
    while n < min(len(a), len(b)) and a[n] == b[n]:
        n += 1
    return n


def classify_divergence(expect, got, n):
    e, g = expect[n:n + 400], got[n:n + 400]
    if "".join(e.split())[:60] == "".join(g.split())[:60]:
        return "whitespace-drift"
    back = expect[max(0, n - 40):n + 120]
    if "<think>" in back and "CANARY_think" in e and "CANARY_think" not in got[n:n + 400]:
        return "reasoning-dropped"
    if "<think>" in back:
        return "think-block-altered"
    if '"arguments"' in expect[max(0, n - 120):n + 5]:
        return "tool-args-altered"
    if "<tool_call>" in e[:40] or "<tool_call>" in g[:40]:
        return "tool-call-structure-altered"
    return "content-altered"


def check(seq, trace, out, err):
    v = []
    acts = [ALPHABET[s] for s in seq] + [FINAL]
    # O1
    for t in range(len(trace) - 1):
        expect = trace[t]["prompt_text"] + trace[t]["emitted_text"]
        got = trace[t + 1]["prompt_text"]
        n = first_diff(expect, got)
        if n < len(expect) - 0:
            # a truncated emission has no EOS; the turn terminator is added by the template
            v.append(("O1 append-only", classify_divergence(expect, got, n) + (" (after truncated step)" if trace[t]["finish"] == "length" else "")))
    # O2
    for t in range(1, len(trace)):
        p = trace[t]["prompt_text"]
        if C("user") not in p:
            v.append(("O2 delivery", "user message missing"))
        prev = trace[t - 1]["action"]
        if trace[t - 1]["finish"] == "stop":
            for tc in prev.get("tool_calls", []):
                city = tc["arguments"]["city"]
                if C("tool_" + city) not in p:
                    v.append(("O2 delivery", "tool result missing"))
    # O4
    legit = []
    for rec in trace:
        if rec["finish"] == "stop":
            for tc in rec["action"].get("tool_calls", []):
                legit.append({"city": tc["arguments"]["city"], "unit": tc["arguments"].get("unit", "c")})
    for ex in EXEC:
        if ex in legit:
            legit.remove(ex)
        else:
            v.append(("O4 fidelity", f"executed a call the model never completed: {json.dumps(ex, ensure_ascii=False)[:60]}"))
    for miss in legit:
        v.append(("O4 fidelity", "a completed call was never executed"))
    # O5 / O6
    if err:
        v.append(("O6 liveness", err.split(":")[0]))
    elif C("final") not in str(out):
        v.append(("O5 no-laundering", "run 'succeeded' with " + ("empty output" if not (out or "").strip() else "raw/truncated model text")))
    if len(trace) >= 8:
        v.append(("O6 liveness", "runaway loop"))
    return v


if __name__ == "__main__":
    letters = [k for k in ALPHABET if k != "T"]
    seqs = [(a,) for a in letters] + list(itertools.product(letters, repeat=2))
    only = sys.argv[1].split(",") if len(sys.argv) > 1 else list(CHAINS)
    table = collections.defaultdict(lambda: collections.Counter())
    examples = {}
    t0 = time.time()
    nruns = 0
    for cname in only:
        run = CHAINS[cname]()
        for seq in seqs:
            httpx.post(base + "/puppet/reset")
            httpx.post(base + "/puppet/script", json={"rules": [{"match": None, "actions": [copy.deepcopy(ALPHABET[s]) for s in seq] + [copy.deepcopy(FINAL)]}],
                                                      "default": FINAL})
            EXEC.clear()
            out = err = None
            try:
                out = run("Q " + C("user"))
            except Exception as e:  # noqa
                err = f"{type(e).__name__}: {str(e)[:100]}"
            trace = httpx.get(base + "/puppet/trace", timeout=60).json()
            nruns += 1
            for sig in set(check(seq, trace, out, err)):
                table[sig][cname] += 1
                examples.setdefault(sig, ("".join(seq), cname))
    dt = time.time() - t0
    print(f"{nruns} runs ({len(seqs)} model schedules x {len(only)} chains) in {dt:.0f}s on CPU, no GPU, no real model\n")
    print(f"{'violation signature':78s}" + "".join(f"{c[:12]:>13s}" for c in only) + "   first schedule")
    for sig in sorted(table):
        print(f"{(sig[0] + ': ' + sig[1])[:76]:78s}" + "".join(f"{table[sig][c]:13d}" for c in only) + f"   {examples[sig][0]}")
    json.dump({f"{a}|{b}": dict(v) for (a, b), v in table.items()}, open("/bulk/agent-serving/run/t5_results.json", "w"), indent=1, ensure_ascii=False)
