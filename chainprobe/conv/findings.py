"""From violations to findings.

One root cause shows up as several violations (a dropped reasoning-only turn is at once a missing turn, changed
tool calls and lost reasoning), in many scenarios, topologies and backends.  A finding is (owner, mechanism):

  framework finding  (framework, mechanism)            counted once per framework
  backend finding    (backend format, mechanism)       counted once per backend
  contract finding   (backend, what it rejects)        a history that clients build from server answers is refused

Never counted: outcomes that are by design or honest (raising on an injected fault, templates dropping older reasoning
at a new user turn, a generation prompt that differs from the later rendering of the turn).

  python -m conv.findings [-v]   reads conv/*.jsonl (+ conv_replay_findings.json) -> conv_final.json
"""
import collections
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import backends as B  # noqa: E402

CANARY = re.compile(r"CANARY_[A-Za-z0-9]+_XQZ")
BY_DESIGN = {"fault:raised", "closure:old-reasoning-removed", "closure:lost-reasoning@user-boundary", "closure:turn-header-differs",
             "delegate:helper-internals-in-lead-history"}


def invariant(kind):
    if kind in ("rejected", "wedged"):
        return "accept"
    return {"log": "log", "render": "carry", "closure": "closure", "act": "act", "delegate": "delegate", "end": "end", "fault": "end"}[kind.split(":")[0]]


BUILTIN_DELEGATION = {"agents", "autogen"}     # frameworks whose agent-as-tool is a library feature; elsewhere the driver follows the documented pattern
_BD = {}


def builtin_delegation(base):
    if base not in _BD:
        _BD[base] = base in BUILTIN_DELEGATION
        if os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), f"drv_{base}.py")):
            import importlib
            _BD[base] = bool(getattr(importlib.import_module("conv.drv_" + base), "BUILTIN_DELEGATION", False))
    return _BD[base]


try:
    TRUNC = json.load(open(B.RUN + "/conv_truncprobe.json"))      # python -m conv.truncprobe
except Exception:  # noqa
    TRUNC = {}


def mechanism(v, r):
    """-> (owner kind, mechanism) or None.  owner kind in {framework, backend, contract}."""
    k, scen, topo = v["kind"], r["scenario"], r["topology"]
    if k in BY_DESIGN:
        return None
    if r["fw"].startswith("smolagents") and (
            k.startswith(("closure:", "log:"))
            or k in ("delegate:helper-failure-laundered", "fault:returned-as-answer")):
        return None                     # smolagents replays history as text ("Calling tools: ..." / "Observation: ...") and answers
        #                                 a model error with an error message and a retry, both by design: these checks do not apply
    if r["fw"].startswith("qwenagent") and k in ("log:tool-result-orphan", "log:tool-result-missing"):
        return ("framework", "tool results are sent without the id of their call")       # one root (drv_qwenagent.py)
    if k == "end:turn-raised" and v.get("after_fault") in (True, "True") and int(v.get("turn") or 0) >= 1 and not r.get("n_rejects") \
            and not r["fw"].startswith("echo"):
        # a later user turn, with no fault of its own and no refusal by the server, fails after an earlier injected fault
        return ("framework", "after a failed turn, later turns of the session keep failing in the client")
    if r["fw"].startswith("praisonai") and k.startswith(("closure:", "log:")):
        return None                     # its chat history keeps the user text and the final answer of a turn only: tool rounds are not replayed
    if r["fw"].startswith("lcclassic") and k.startswith(("closure:", "log:")):
        return None                     # the classic AgentExecutor's message history keeps input and output of a turn only (documented)
    if r["fw"].startswith("griptape") and k.startswith(("closure:", "log:")):
        return None                     # Griptape's conversation memory keeps (input, output) per run by design: tool rounds are not replayed
    if r["fw"].startswith("msagent") and r["stream"] and k in ("log:tool-result-orphan", "log:tool-result-missing", "log:assistant-turn-extra",
                                                                "log:tool-calls-changed") and not scen.startswith(("fault", "tool-error", "empty", "helper")):
        return ("framework", "a streamed assistant turn with text and tool calls is replayed as several messages")
    if r["fw"].startswith("langroid") and "engine-error" in scen:
        return None                     # the client library retries HTTP 500 itself (not configurable): the injected failure is absorbed
    if r["fw"].startswith("camel") and k in ("log:tool-calls-changed", "log:content-lost", "log:call-id-changed", "log:arguments-changed",
                                              "closure:earlier-history-rewritten", "closure:respelled", "closure:lost-text",
                                              "closure:lost-arguments", "log:tool-result-missing", "log:tool-result-orphan") and (
            v.get("side") != "server" or k == "closure:earlier-history-rewritten"):
        # one root (conv/drv_camel.py): the model backend's message preprocessing moves later tool rounds behind the answer
        return ("framework", "earlier tool rounds are sent in a different order than they happened")
    K = r.get("_k")
    if K is None:
        K = r["_k"] = {(x["kind"], x.get("agent")) for x in r["violations"]}
    kinds = {a for a, _ in K}
    if r.get("n_rejects") and k.startswith(("end:", "log:assistant-turn", "log:tool-calls-changed", "log:content-lost", "delegate:task", "delegate:helper-answer", "act:not")):
        return None           # what follows a rejected request is a consequence of the contract finding
    if k == "rejected":
        if v.get("after_fault") and scen.startswith("fault-engine"):
            return None
        msg = re.sub(r"\d+", "N", v.get("msg", ""))
        m = re.search(r'"message":"([^"]{0,70})', msg)
        text = m.group(1) if m and m.group(1) else ""
        if not text and str(v.get("status")) == "500":
            return None           # an engine error without a message is the puppet failing to spell an action, not the server refusing a history
        return ("contract", "rejects a history that clients built from server answers: " + (text or "HTTP " + str(v.get("status"))))
    if k == "wedged":
        return ("framework", "session stays unusable after a rejected request (every later turn fails)")
    if k.startswith("closure:") or k.startswith("render:"):
        if v.get("side") == "?" or (topo == "handoff" and k.startswith("closure:") and v.get("side") != "client"):
            return None                 # no turn-by-turn log in a hand-off: not attributable
        owner = "framework" if v.get("side") == "client" else "backend"
        if k == "closure:earlier-history-rewritten" and not r["fw"].startswith("echo"):
            owner = "framework"         # only a client can change turns that were already sent; a format's own rewriting shows with the faithful client
        if owner == "framework" and k in ("closure:respelled", "closure:whitespace") and "log:arguments-changed" in kinds:
            if any(x["kind"] == "log:arguments-changed" and "invalid" in str(x.get("expect")) for x in r["violations"]):
                return None             # arguments that were cut off: the LOG finding for that call is the root
            return ("framework", "tool-call arguments in history differ from what the server returned")
        if owner == "framework" and k == "closure:lost-text":
            return ("framework", "text that the model wrote next to a tool call is dropped from the history")
        if k == "render:not-rendered" and re.match(r"CANARY_c?r\d", str(v.get("canary"))):
            return None                 # reasoning that the response carried as text; templates remove reasoning from history by design
        lost_call = any(x["kind"] == "render:not-rendered" and x.get("where") == "assistant.tool_call" and x.get("backend") == v.get("backend")
                        for x in r["violations"])
        if lost_call and k in ("closure:respelled", "closure:whitespace", "closure:lost-arguments", "closure:earlier-history-rewritten"):
            return None                 # one root: the tool calls of an assistant turn are not rendered
        if k == "closure:respelled" and set(CANARY.findall(str(v.get("emitted")))) - set(CANARY.findall(str(v.get("replayed")))):
            k = "closure:lost-text"     # the excerpt shows what was dropped
        if k in ("closure:respelled", "closure:whitespace") and re.search(r"<think>\s*</think>", str(v.get("emitted"))) \
                and "<think>" not in str(v.get("replayed")):
            return ("framework", "reasoning is not sent back within a tool loop")      # an empty reasoning block, dropped with the reasoning field
        return (owner, {"closure:whitespace": "own output is not reproduced in the next prompt (whitespace)",
                        "closure:respelled": "own output is not reproduced in the next prompt (re-spelled)",
                        "closure:lost-text": "text emitted next to a tool call is missing from the next prompt",
                        "closure:lost-arguments": "tool-call arguments are missing from the next prompt",
                        "closure:lost-reasoning": ("reasoning is not sent back within a tool loop" if v.get("side") == "client" else
                                                   "reasoning sent back by the client inside a tool loop is not rendered"),
                        "closure:earlier-history-rewritten": "earlier turns are rewritten between two prompts",
                        "render:not-rendered": "part of the request never reaches the model (" + str(v.get("where")) + ")",
                        "render:rendered-twice": "part of the request reaches the model twice"}.get(k, k))
    if scen == "reasoning-only-turn" and k in ("log:assistant-turn-missing", "log:tool-calls-changed", "log:content-lost", "log:reasoning-dropped"):
        return ("framework", "a reasoning-only model turn disappears from the stored history")
    if k == "log:reasoning-dropped":
        return ("framework", "reasoning is not sent back within a tool loop")
    if k == "log:reasoning-moved-to-content":
        return ("framework", "reasoning is sent back as answer text")
    if k == "act:executed-uncompleted-call":
        be = r["C"] if v.get("agent") == "C" else r["P"]
        pr = (TRUNC.get(be) or {}).get(("helper" if v.get("agent") == "C" else "lead") + ("/s" if r["stream"] else "/n")) or {}
        if pr.get("valid_args"):        # the server already returned a complete call for the cut output, with finish_reason=length
            return ("framework", "runs the tool calls of a response that was cut by the token limit")
        return ("framework", "completes cut-off tool-call arguments itself and runs the tool")
    if k == "fault:returned-as-answer" and str(v.get("fault")) == "fallback":
        return ("framework", "after a fallback the turn does not end with the model's answer")
    if k == "fault:returned-as-answer":
        if "engine" in str(v.get("fault")) and sum(1 for c in r.get("calls") or [] if str(c.get("turn")) == str(v.get("turn"))) < 2:
            return None                 # the conversation never reached the injected failure (the first call was not returned as a call)
        if "engine" in str(v.get("fault")):
            return ("framework", "an answer interrupted by an engine failure is returned as the final answer")
        return ("framework", "cut-off tool-call markup is returned as the final answer")
    if k == "delegate:helper-failure-laundered":
        cut = "trunc" in v.get("fault", "")
        if cut and (("act:executed-uncompleted-call", "C") in K or "CANARY_cfin" in str(v.get("lead_saw"))):
            return None                 # the helper ran the cut call, or recovered from it, and went on to answer
        if builtin_delegation(r["fw"].partition("@")[0]):
            return ("framework", "agent-as-tool hands a failed helper run (cut off, or empty) to the lead as an ordinary result")
        # delegation written after the documented pattern returns run().output: same root as the single-agent finding
        return ("framework", "cut-off tool-call markup is returned as the final answer") if cut else None
    if k == "log:tool-result-missing":
        return ("framework", "tool calls without results stay in the stored history after a failure")
    if k == "log:tool-result-orphan":
        return ("framework", "a tool result without its call is sent")
    if k == "log:arguments-changed":
        if "invalid" in str(v.get("expect")):
            if "INVALID_JSON" in str(v.get("got")):
                return None             # a deliberate placeholder for arguments that are not JSON; history stays acceptable
            if "act:executed-uncompleted-call" not in kinds:
                return ("framework", REWRITTEN)     # the call is not run, but the history shows other arguments than the model wrote
            return ("framework", "completes cut-off tool-call arguments itself and runs the tool")
        return ("framework", "tool-call arguments in history differ from what the server returned")
    if k == "log:several-system-messages":
        return ("framework", "a system message is inserted in the middle of the conversation")
    if k == "log:call-id-changed":
        return ("framework", "tool-call ids are replaced before the history is sent back")
    if k == "log:duplicate-call-id":
        return ("framework", "two tool calls in one history share an id")
    if k == "end:extra-model-call" and topo == "handoff" and int(v.get("ran", 0)) >= 10:
        return ("framework", "an empty model turn makes the agent team loop until its message limit")
    if k == "end:extra-model-call" and topo != "handoff":
        return ("framework", "an extra model call after an empty model turn")
    if k == "end:model-call-missing" and v.get("agent") == "C":
        return None                     # the helper was not asked (a lost or unspellable delegation): DELEGATE covers it
    if k in ("end:model-call-missing", "end:final-answer-lost") and not v.get("after_fault") and topo != "handoff":
        return ("framework", "the run ends before the model's final answer" + (" (streaming)" if r["stream"] else ""))
    if k == "delegate:helper-answer-lost" and "delegate:task-lost" in kinds:
        return None                     # one root: the delegation itself did not go through
    if k in ("delegate:task-lost", "delegate:helper-answer-lost"):
        if ("end:model-call-missing", "P") in K or "end:final-answer-lost" in kinds:
            return None                 # the lead's run ended early: that is the root
        return ("framework", "delegation loses " + ("the task" if k.endswith("task-lost") else "the helper's answer"))
    if k in ("act:executed-twice", "act:phantom-execution"):
        return ("framework", "a tool is executed that no model call requested, or twice")
    if k in ("log:tool-calls-changed", "log:content-lost") and "log:assistant-turn-missing" in kinds:
        return None                     # a missing turn shifts every later comparison
    if k.startswith("log:assistant-turn") and "@responses" in r["fw"]:
        return None                     # a Responses client may continue from a stored response instead of resending the turns
    if k in ("log:assistant-turn-missing", "log:assistant-turn-extra", "log:tool-calls-changed", "log:content-lost") and topo != "handoff":
        if k == "log:content-lost":
            return ("framework", "text that the model wrote next to a tool call is dropped from the history")
        return ("framework", "stored history is not the log of the server's answers (" + k.split(":")[1] + ")")
    return None       # act:not-executed, end:turn-raised and others are consequences of a backend or contract finding


# Behaviour that the library documents or that its code states as intended (conv/ROOT_CAUSES.md has the quotations).
# Such findings are listed, because their consequences cross component boundaries, but they are not counted as defects.
DOCUMENTED = {("pydanticai", "a system message is inserted in the middle of the conversation"),
              ("pydanticai", "an extra model call after an empty model turn"),
              ("pydanticai", "cut-off tool-call markup is returned as the final answer"),
              ("langgraph", "a reasoning-only model turn disappears from the stored history"),
              ("langgraph", "reasoning is not sent back within a tool loop"),
              ("langgraph", "tool-call ids are replaced before the history is sent back"),
              ("litellm/anthropic", "tool-call ids are replaced before the history is sent back"),      # normalised to Anthropic's id pattern
              # the five frameworks added later; quotations are in the header of each conv/drv_<name>.py and in the agents' reports
              ("strands", "stored history is not the log of the server's answers (assistant-turn-extra)"),      # blank text is replaced by "[blank text]"
              ("strands", "a reasoning-only model turn disappears from the stored history"),                    # reasoningContent warning
              ("strands", "reasoning is not sent back within a tool loop"),
              ("haystack", "cut-off tool-call markup is returned as the final answer"),                         # exit_reason "length" on the result
              ("haystack", "an extra model call after an empty model turn"),
              ("haystack", "a reasoning-only model turn disappears from the stored history"),
              ("haystack", "reasoning is not sent back within a tool loop"),
              ("agno", "tool-call ids are replaced before the history is sent back"),
              ("adk", "stored history is not the log of the server's answers (tool-calls-changed)"),            # unanswered calls are dropped on purpose
              ("smolagents", "an extra model call after an empty model turn"),
              ("crewai", "an extra model call after an empty model turn"),
              ("agentscope", "an extra model call after an empty model turn"),                                # "Keep the ReAct loop running so the model can produce text ..."
              ("agentscope", "stored history is not the log of the server's answers (assistant-turn-missing)"), # "skip thinking blocks silently"
              ("anthropicsdk", "cut-off tool-call markup is returned as the final answer"),
              ("praisonai", "cut-off tool-call markup is returned as the final answer"),                       # documented continuation: re-prompt and stitch                    # "stop: terminal; the turn is the final message ..."
              # discussed in the project's tracker and kept as intended (conv/UPSTREAM_MATCHES_B.md)
              ("langroid", "runs the tool calls of a response that was cut by the token limit"),
              ("semantickernel", "runs the tool calls of a response that was cut by the token limit"),
              ("agentscope", "runs the tool calls of a response that was cut by the token limit"),
              # raised upstream by others and closed without a change (conv/UPSTREAM_MATCHES_A.md)
              ("agents", "runs the tool calls of a response that was cut by the token limit"),
              ("langgraph", "tool calls without results stay in the stored history after a failure"),
              # the JavaScript sibling of the Agents SDK: same design, and its loop is documented to re-run when there is no final output
              ("openaiagentsjs", "runs the tool calls of a response that was cut by the token limit"),
              ("openaiagentsjs", "an extra model call after an empty model turn"),
              ("langroid", "delegation loses the task"),
              ("langroid", "stored history is not the log of the server's answers (tool-calls-changed)"),      # a cut tool call is discarded, with a note                                                       # "we don't yet support multi-tools with ... orch tools"
              ("langroid", "an extra model call after an empty model turn"),                                   # the empty reply is treated as invalid and re-sent                                     # "repeating it once if the answer came back empty"
              ("adk", "own output is not reproduced in the next prompt (re-spelled)"),                         # same: the unanswered call is dropped
              ("haystack", "stored history is not the log of the server's answers (assistant-turn-missing)"),   # "This tool call will be skipped"
              ("strands", "stored history is not the log of the server's answers (tool-calls-changed)")}        # cut tool-use blocks are replaced by text                                  # error + retry until max_steps

def timing():
    """Wall-clock span of the result files and the summed duration of the jobs, from the logs of the final runs."""
    ts = [os.path.getmtime(f) for f in glob.glob(B.RUN + "/conv/*.jsonl")]
    job = 0
    for lg in glob.glob(B.RUN + "/conv_[fgh]*.log"):
        job += sum(int(x) for x in re.findall(r"violations, (\d+)s", open(lg).read()))
    return {"wall_seconds": round(max(ts) - min(ts)) if ts else 0, "job_seconds": job}


REWRITTEN = "cut-off tool-call arguments are replaced in the history that is sent back (the call is not run)"

ECHO_SERVER = {"an answer interrupted by an engine failure is returned as the final answer":
               "an engine failure in mid-answer is not signalled: the stream ends as if the answer were complete"}


def main():
    """Owners.  framework: the client library (whatever dialect it spoke).  backend: a model format, when the mechanism
    shows through the chat dialect.  adapter: a dialect endpoint of the frontend (Responses, Anthropic Messages), when the
    mechanism shows only through that dialect -- one finding per (dialect, mechanism), however many formats it hits.
    The faithful client (conv/echo.py) sends back what the server returned, so what it exposes is the serving side's."""
    V = "-v" in sys.argv
    new = lambda: {"runs": 0, "backends": set(), "topologies": set(), "scenarios": set(), "cross": 0, "ex": None, "fws": set(), "inv": set(),
                   "min_turn": 99, "stream": set(), "same": 0, "dialects": set(), "echo": set()}
    F = collections.defaultdict(new)
    anomalies = collections.Counter()
    excluded_convs = 0
    echo_bes = set()
    GW = collections.defaultdict(new)
    direct = collections.defaultdict(set)        # format -> mechanisms the faithful client shows without the gateway
    convs, per_topo = 0, collections.Counter()
    per_fw, per_fw_topo, bes, nviol, jobs, calls, clean = collections.Counter(), collections.Counter(), set(), 0, 0, 0, 0
    # A client-format-mode combination enters the analysis only if plain single-agent conversations run as scripted on it.
    # Where they do not (a parser that does not return a scripted call as a call, a stop sequence that breaks streaming),
    # the conversation is not the scripted one and what follows would be consequences of single-response defects.
    broken = collections.defaultdict(set)
    for fn in sorted(glob.glob(B.RUN + "/conv/*__single__*.jsonl")) + sorted(glob.glob(B.RUN + "/conv/*__switch__*.jsonl")):
        name = os.path.basename(fn)[:-6].split("__")
        if name[4].endswith("c") or (name[1] == "switch" and name[2] != name[3]):
            continue
        for l in open(fn):
            r = json.loads(l)
            if r.get("scenario") in ("long-loop", "three-turns", "rich-then-more") and "violations" in r:
                bad = {v["kind"] for v in r["violations"]} & {"end:model-call-missing", "end:final-answer-lost", "end:extra-model-call", "end:turn-raised",
                                                             "act:not-executed", "act:phantom-execution", "act:executed-twice"}
                if bad:
                    broken[(r["fw"], bool(r["stream"]))].add(r["P"])
    for fn in sorted(glob.glob(B.RUN + "/conv/*.jsonl")):
        jobs += os.path.getsize(fn) > 120            # a file with only a "skipped" line is not a job
        for l in open(fn):
            r = json.loads(l)
            if "violations" not in r:
                continue
            off = broken.get((r["fw"], bool(r["stream"])), ())
            if r["P"] in off or r["C"] in off:
                excluded_convs += 1
                continue
            gw = r["fw"].endswith("+gw")                 # the faithful client behind the gateway
            base, _, dialect = r["fw"].replace("+gw", "").partition("@")
            dialect = dialect or "chat"
            convs += 1
            topo = r["topology"] + ("+compact" if r.get("compact") else "")
            per_topo[topo] += 1
            per_fw[r["fw"]] += 1
            per_fw_topo[r["fw"] + "/" + topo] += 1
            bes.update((r["P"], r["C"]))
            if base == "echo":
                echo_bes.update((r["P"], r["C"]))
            nviol += len(r["violations"])
            calls += len(r.get("calls") or [])
            clean += not any(mechanism(v, r) for v in r["violations"])
            for v in r["violations"]:
                m = mechanism(v, r)
                if m is None:
                    continue
                kind, mech = m
                be = v.get("backend") or (r["C"] if v.get("agent") == "C" else r["P"])
                if v["kind"] == "wedged":       # the backend that refuses the history, not the one the conversation started on
                    be = next((x["backend"] for x in r["violations"] if x["kind"] == "rejected" and x.get("backend")), be)
                if gw:              # decided after the pass: the gateway's, unless the direct faithful client shows it on that format
                    g = GW[(dialect, mech)]
                    g["runs"] += 1; g["backends"].add(be); g["topologies"].add(topo); g["scenarios"].add(r["scenario"])
                    g["inv"].add(invariant(v["kind"])); g["stream"].add(bool(r["stream"])); g["same"] += r["P"] == r["C"]; g["cross"] += r["P"] != r["C"]
                    if v.get("turn") is not None:
                        g["min_turn"] = min(g["min_turn"], int(v["turn"]))
                    g["ex"] = g["ex"] or {"fw": r["fw"], "topology": r["topology"], "scenario": r["scenario"], "P": r["P"], "C": r["C"], "stream": r["stream"],
                                          **{k_: (str(x)[:200]) for k_, x in v.items() if k_ not in ("side", "call")}}
                    continue
                if base == "echo":
                    direct[be].add(mech)
                if base == "echo" and kind == "framework":
                    if mech not in ECHO_SERVER:
                        anomalies[(r["fw"], be, mech)] += 1       # the faithful client is honest by construction: inspect, do not count
                        continue
                    kind, mech = "backend", ECHO_SERVER[mech]
                owner = base if kind == "framework" else be
                f = F[(kind, owner, mech)]
                f["runs"] += 1
                f["backends"].add(be); f["topologies"].add(topo); f["scenarios"].add(r["scenario"])
                f["cross"] += r["P"] != r["C"]
                f["same"] += r["P"] == r["C"]
                f["fws"].add(base)
                f["dialects"].add(dialect)
                if base == "echo":
                    f["echo"].add(dialect)
                f["inv"].add(invariant(v["kind"]))
                f["stream"].add(bool(r["stream"]))
                if v.get("turn") is not None:
                    f["min_turn"] = min(f["min_turn"], int(v["turn"]))
                if f["ex"] is None or (base != "echo" and f["ex"]["fw"].startswith("echo") and kind == "framework"):
                    f["ex"] = {"fw": r["fw"], "topology": r["topology"], "scenario": r["scenario"], "P": r["P"], "C": r["C"], "stream": r["stream"],
                               **{k_: (str(x)[:200]) for k_, x in v.items() if k_ not in ("side", "call")}}
    # ---- serving-side mechanisms that never show through the chat dialect belong to the dialect endpoint, not to a format
    G = {}
    for (kind, owner, mech), f in F.items():
        if kind in ("backend", "contract") and "chat" not in f["dialects"]:
            for d in sorted(f["dialects"]):
                g = G.setdefault(("adapter", d, ("rejects: " if kind == "contract" else "") + mech.replace("rejects a history that clients built from server answers: ", "")), new())
                for k_ in ("backends", "topologies", "scenarios", "fws", "inv", "stream", "dialects"):
                    g[k_] |= f[k_]
                g["echo"] |= f["echo"] & {d}
                g["runs"] += f["runs"]; g["cross"] += f["cross"]; g["same"] += f["same"]; g["min_turn"] = min(g["min_turn"], f["min_turn"])
                g["ex"] = g["ex"] or f["ex"]
        else:
            G[(kind, owner, mech)] = f
    for (dialect, mech), g in GW.items():
        g["backends"] = {b for b in g["backends"] if mech not in direct[b]}
        if g["backends"]:
            g["dialects"] = {dialect + "+gw"}
            g["echo"] = {dialect}
            g["fws"] = {"echo"}
            G[("gateway", "litellm/" + dialect, mech)] = g
    for (kind, owner, mech) in [k_ for k_ in G if k_[0] == "framework" and k_[2] == REWRITTEN]:
        if ("framework", owner, "completes cut-off tool-call arguments itself and runs the tool") in G:
            del G[(kind, owner, mech)]          # the same handling of cut arguments, seen where the tool did not run
    served = collections.defaultdict(set)       # mechanism -> formats on which the faithful client shows it
    for (kind, owner, mech), f in G.items():
        if kind == "backend" and f["echo"]:
            served[mech].add(owner)
    out = []
    for (kind, owner, mech), f in sorted(G.items(), key=lambda kv: (kv[0][0], kv[0][1], -kv[1]["runs"])):
        real = f["fws"] - {"echo"}
        if kind == "gateway":
            robust = len(f["backends"]) >= 2                       # the same translation defect on two model formats
        elif kind == "framework":
            f["backends"] -= served.get(mech, set())               # there it is the format's own doing
            robust = len(f["backends"]) >= 2                       # not an artefact of one odd backend
        elif f["echo"] or kind == "contract":
            robust = bool(f["echo"]) or len(real) >= 2            # the server's own answer, sent back verbatim, breaks the invariant
        else:
            # Only frameworks show it and the faithful client is clean: the request equals the server's answer in the
            # canonical view, yet the prompt differs.  Neither side alone is wrong: an interoperability finding.
            kind, robust = "interop", len(real) >= 2
        out.append({"kind": kind, "owner": owner, "mechanism": mech, "runs": f["runs"], "backends": sorted(f["backends"]), "frameworks": sorted(real),
                    "dialects": sorted(f["dialects"]), "faithful_client": sorted(f["echo"]), "documented": (owner, mech) in DOCUMENTED,
                    "topologies": sorted(f["topologies"]), "scenarios": sorted(f["scenarios"]), "cross_backend_runs": f["cross"],
                    "same_backend_runs": f["same"], "robust": robust, "invariants": sorted(f["inv"]),
                    "min_user_turn": None if f["min_turn"] == 99 else f["min_turn"], "stream_modes": sorted(f["stream"]), "example": f["ex"]})
    rep = None
    try:
        rep = json.load(open(B.RUN + "/conv_replay_findings.json"))
    except Exception:  # noqa
        pass
    json.dump({"conversations": convs, "per_topology": dict(per_topo), "per_framework": dict(per_fw), "per_framework_topology": dict(per_fw_topo),
               "backends": sorted(bes), "jobs": jobs, "raw_violations": nviol, "model_calls": calls, "clean_conversations": clean,
               "core_backends": sorted({b for fn in glob.glob(B.RUN + "/conv/*.jsonl") if not os.path.basename(fn).startswith("echo")
                                        for b in os.path.basename(fn).split("__")[2:4]}),
               "echo_backends": sorted(echo_bes),
               "timing": timing(), "excluded_conversations": excluded_convs,
               "models": {n: B.model(n) for n in B.ZOO},
               "excluded_combinations": sorted([fw, "stream" if st else "plain", b] for (fw, st), bs in broken.items() for b in bs),
               "faithful_client_anomalies": [{"fw": a, "backend": b, "mechanism": c, "runs": n} for (a, b, c), n in sorted(anomalies.items())],
               "findings": out, "replay": rep}, open(B.RUN + "/conv_final.json", "w"), indent=1, ensure_ascii=False)
    rob = [o for o in out if o["robust"]]
    print(f"{convs} conversations {dict(per_topo)}")
    print(f"findings: {len(out)}  robust: {len(rob)}  by kind: {dict(collections.Counter(o['kind'] for o in rob))}")
    for o in out:
        print(f"{'  ' if o['robust'] else '? '}{o['kind']:9s} {o['owner']:12s} {o['mechanism'][:80]:80s} runs={o['runs']:5d} be={len(o['backends']):2d} "
              f"fw={len(o['frameworks'])} d={','.join(x[:4] for x in o['dialects'])} echo={','.join(x[:4] for x in o['faithful_client']) or '-'} topo={','.join(t[:3] for t in o['topologies'])}")
        if V:
            print("        ", {k: v for k, v in o["example"].items() if k not in ("kind",)})
    for a in sorted(anomalies.items()):
        print("  faithful-client anomaly:", a)


if __name__ == "__main__":
    main()
