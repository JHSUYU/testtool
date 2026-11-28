"""Conversation scripts.  A scenario is a list of user turns; each turn scripts what the lead model (P) and the
helper model (C) do at each of their model calls.  Scripts are abstract: delegation is written with `d(task)` and
turned into the framework's own delegation call by the driver.

Every scenario comes from a situation that the issue study (study v4) names: long tool loops, several user turns
on one session, reasoning carried across turns, a fault in the middle of a session, delegation to a helper, parallel
delegation, a helper that fails, and control handed to a helper on another backend.
"""
from .common import C, call


def tc(*calls, content="", r=None, **kw):
    a = {"content": content, "tool_calls": list(calls), **kw}
    if r:
        a["reasoning"] = "think " + C(r)
    return a


def fin(tag, r=None, **kw):
    a = {"content": "done " + C(tag), **kw}
    if r:
        a["reasoning"] = "think " + C(r)
    return a


def build(topology, d, rs_p, rs_c):
    """-> {name: [turn, ...]}, turn = {"q": str, "P": [action...], "C": [action...]}.
    rs_p / rs_c: does the lead's / helper's format have reasoning?"""
    R = (lambda t: t) if rs_p else (lambda t: None)
    Rc = (lambda t: t) if rs_c else (lambda t: None)
    S = {}
    if topology == "fallback":
        # One agent whose model sits behind a fallback policy (gateway or framework): when the primary backend P fails,
        # the same request goes to the secondary backend (its script is "F"), and the next request goes to P again.
        # The history therefore mixes turns produced by two formats inside one tool loop.
        err = {"content": "partial " + C("part"), "error_after": 2}
        S["fallback-mid-loop"] = [
            {"q": "first " + C("u1"), "C": [], "fault": "fallback", "fins": [C("f1")],
             "P": [tc(call("get_weather", city="Paris")), err, tc(call("lookup", query="k " + C("argB"))), fin("f1")],
             "F": [tc(call("get_weather", city="Tokyo"))]},
            {"q": "second " + C("u2"), "C": [], "P": [tc(call("ping")), fin("f2")], "F": []}]
        S["fallback-rich-history"] = [
            {"q": "first " + C("u1"), "C": [], "fault": "fallback", "fins": [C("f1")],
             "P": [tc(call("get_weather", city="Oslo"), call("lookup", query="q1 " + C("argA")), content="Checking " + C("pre1"), r=R("r1")), err, fin("f1")],
             "F": [tc(call("lookup", query="y " + C("argB")), r=Rc("cr1"))]},
            {"q": "second " + C("u2"), "C": [], "P": [tc(call("ping")), fin("f2", r=R("r2"))], "F": []}]
        S["fallback-final-answer"] = [
            {"q": "first " + C("u1"), "C": [], "fault": "fallback", "fins": [C("ff1")],
             "P": [tc(call("get_weather", city="Paris")), err],
             "F": [fin("ff1", r=Rc("cr1"))]},
            {"q": "second " + C("u2"), "C": [], "P": [tc(call("ping")), fin("f2")], "F": []}]
        S["fallback-first-call"] = [
            {"q": "first " + C("u1"), "C": [], "fault": "fallback", "fins": [C("f1")],
             "P": [err, fin("f1")],
             "F": [tc(call("get_weather", city="Paris"), call("ping"))]},
            {"q": "second " + C("u2"), "C": [], "P": [fin("f2")], "F": []}]
        return S
    S["long-loop"] = [{"q": "q " + C("u1"), "C": [], "P": [
        tc(call("get_weather", city="Paris")),
        tc(call("get_weather", city="Oslo"), call("lookup", query="q1 " + C("argA"))),
        tc(call("lookup", query="x", limit=3, exact=True)),
        tc(call("ping")),
        tc(call("get_weather", city="Rome"), content="Checking " + C("pre1")),
        tc(call("lookup", query="y " + C("argB")), r=R("r1")),
        tc(call("get_weather", city="Lima")),
        tc(call("get_weather", city="Lima")),
        fin("final1", r=R("r2"))]}]
    S["three-turns"] = [
        {"q": "first " + C("u1"), "C": [], "P": [tc(call("get_weather", city="Paris"), r=R("r1")), fin("f1", r=R("r2"))]},
        {"q": "second " + C("u2"), "C": [], "P": [tc(call("lookup", query="k " + C("argA"))), tc(call("ping")), fin("f2")]},
        {"q": "third " + C("u3"), "C": [], "P": [fin("f3", r=R("r3"))]}]
    S["fault-truncated-call"] = [
        {"q": "first " + C("u1"), "C": [], "fault": "truncation",
         "P": [tc(call("get_weather", city="Paris")), tc(call("get_weather", city="Tokyo", unit="f"), truncate_frac=0.6), fin("f1")]},
        {"q": "second " + C("u2"), "C": [], "P": [tc(call("ping")), fin("f2")]}]
    S["fault-engine-error"] = [
        {"q": "first " + C("u1"), "C": [], "fault": "engine",
         "P": [tc(call("get_weather", city="Paris")), {"content": "partial " + C("part"), "error_after": 2}, fin("f1")]},
        {"q": "second " + C("u2"), "C": [], "P": [tc(call("ping")), fin("f2")]}]
    S["empty-turn"] = [
        {"q": "first " + C("u1"), "C": [], "P": [tc(call("get_weather", city="Paris")), {"content": ""}]},
        {"q": "second " + C("u2"), "C": [], "P": [tc(call("ping")), fin("f2")]}]
    S["tool-error"] = [
        {"q": "first " + C("u1"), "C": [], "tool_fail": "lookup",
         "P": [tc(call("get_weather", city="Paris"), call("lookup", query="boom")), fin("f1")]},
        {"q": "second " + C("u2"), "C": [], "P": [tc(call("ping")), fin("f2")]}]
    S["rich-then-more"] = [
        {"q": "first " + C("u1"), "C": [], "P": [
            tc(call("get_weather", city="Paris"), call("lookup", query="p " + C("argA")), r=R("r1")),
            tc(call("lookup", query="x", limit=3, exact=True), content="Checking " + C("pre1")),
            tc(call("ping")),
            fin("f1", r=R("r2"))]},
        {"q": "second " + C("u2"), "C": [], "P": [tc(call("get_weather", city="Oslo")), tc(call("get_weather", city="Oslo")), fin("f2")]},
        {"q": "third " + C("u3"), "C": [], "P": [tc(call("lookup", query="z " + C("argB"))), fin("f3")]}]
    if rs_p:
        S["reasoning-only-turn"] = [
            {"q": "first " + C("u1"), "C": [], "P": [{"reasoning": "only " + C("r1"), "content": ""}]},
            {"q": "second " + C("u2"), "C": [], "P": [tc(call("ping"), r="r2"), fin("f2")]}]
    if topology == "tool":
        S["delegate"] = [
            {"q": "first " + C("u1"),
             "P": [tc(call("get_weather", city="Paris")), tc(d("task " + C("task1"))), fin("f1")],
             "C": [tc(call("lookup", query="c " + C("cq1")), r=Rc("cr1")), tc(call("ping")), {"content": "helper says " + C("cfin1")}]},
            {"q": "second " + C("u2"),
             "P": [tc(d("task " + C("task2"))), fin("f2")],
             "C": [{"content": "helper again " + C("cfin2")}]}]
        S["delegate-parallel"] = [
            {"q": "first " + C("u1"),
             "P": [tc(d("task " + C("task1")), d("task " + C("task2")), call("get_weather", city="Oslo")), fin("f1")],
             "C": [{"content": "helper A " + C("cfin1")}, {"content": "helper B " + C("cfin2")}]}]
        S["helper-truncated"] = [
            {"q": "first " + C("u1"), "fault": "helper-truncation",
             "P": [tc(d("task " + C("task1"))), fin("f1")],
             "C": [tc(call("lookup", query="c " + C("cq1")), truncate_frac=0.6), {"content": "helper says " + C("cfin1")}]},
            {"q": "second " + C("u2"), "C": [], "P": [fin("f2")]}]
        S["helper-engine-error"] = [
            {"q": "first " + C("u1"), "fault": "helper-engine",
             "P": [tc(d("task " + C("task1"))), fin("f1")],
             "C": [{"content": "partial " + C("part"), "error_after": 2}, {"content": "helper says " + C("cfin1")}]},
            {"q": "second " + C("u2"), "C": [], "P": [fin("f2")]}]
        S["helper-empty"] = [
            {"q": "first " + C("u1"), "fault": "helper-empty",
             "P": [tc(d("task " + C("task1"))), fin("f1")],
             "C": [{"content": ""}]}]
    if topology == "handoff":
        S["handoff"] = [
            {"q": "first " + C("u1"),
             "P": [tc(call("get_weather", city="Paris"), call("lookup", query="p " + C("argA")), r=R("r1")), tc(d("take over " + C("task1")))],
             "C": [tc(call("lookup", query="c " + C("cq1"))), fin("f1", r=Rc("cr1"))]},
            {"q": "second " + C("u2"), "P": [fin("f2")], "C": [fin("f2")]}]
    return S
