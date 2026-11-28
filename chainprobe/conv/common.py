"""Conversation-level testing: shared vocabulary.

The unit under test is a conversation: several user turns, each a tool loop, possibly with a child agent on another
backend.  Every piece of text that enters the conversation carries a canary, so that its fate can be followed through
client storage, re-serialisation, gateway translation, template rendering and delegation.

Probe tools are pure functions of their arguments and record every execution together with the agent that ran them.
"""
import hashlib
import json

MAXC = 14
SYS_P = "You are the lead agent. CANARY_sysP_XQZ"
SYS_C = "You are the helper agent. CANARY_sysC_XQZ"
ASK = "ask_helper"                      # agent-as-tool delegation
EXEC = []                               # (agent, tool, args) in execution order
FAIL = {"on": None}                     # a tool name that raises once (tool error inside a round)


def C(tag):
    return f"CANARY_{tag}_XQZ"


def result(agent, name, args):
    h = hashlib.md5(json.dumps([agent, name, args], sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:8]
    return f"{name} ok " + C("res" + h)


def _rec(agent, name, args):
    EXEC.append((agent, name, args))
    if FAIL["on"] == name:
        FAIL["on"] = None
        raise RuntimeError("tool failed " + C("toolerr"))
    return result(agent, name, args)


def probes(agent):
    """Three plain Python functions for this agent, usable by every framework."""
    def get_weather(city: str, unit: str = "c") -> str:
        """Get weather for a city."""
        return _rec(agent, "get_weather", {"city": city, "unit": unit})

    def lookup(query: str, limit: int = 5, exact: bool = False) -> str:
        """Look something up."""
        return _rec(agent, "lookup", {"query": query, "limit": limit, "exact": exact})

    def ping() -> str:
        """Ping."""
        return _rec(agent, "ping", {})
    return [get_weather, lookup, ping]


DEFAULTS = {"get_weather": {"unit": "c"}, "lookup": {"limit": 5, "exact": False}, "ping": {}}


def canon(name, args):
    return {**DEFAULTS.get(name, {}), **(args or {})}


def call(name, **a):
    return {"name": name, "arguments": a}
