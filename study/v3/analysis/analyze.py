"""Study v3 analysis: distributions, cross-tabulations and inter-coder agreement.

  python analyze.py            -> results.json, tables.md (in this directory)
Everything the paper cites from the study comes out of results.json; nothing is typed by hand.
"""
import collections
import glob
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
V3 = os.path.dirname(HERE)
DIMS = ["component", "symptom", "loud", "trigger_output", "trigger_request", "delivery", "chunk_dependent",
        "root_pattern", "scripted", "needs_history", "sibling"]


def load(pattern):
    out = {}
    for f in sorted(glob.glob(os.path.join(V3, pattern))):
        for r in json.load(open(f)):
            out[r["id"]] = r
    return out


def sample(pattern):
    out = {}
    for f in sorted(glob.glob(os.path.join(V3, "sample", pattern))):
        for r in json.load(open(f)):
            out[r["id"]] = r
    return out


def dist(rows, key, f=lambda r: True):
    c = collections.Counter(str(r.get(key)) for r in rows if f(r))
    n = sum(c.values())
    return {"n": n, "counts": dict(c.most_common()), "pct": {k: round(100 * v / n, 1) for k, v in c.most_common()} if n else {}}


def kappa(a, b):
    n = len(a)
    if not n:
        return None, None
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = collections.Counter(a), collections.Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    return round(po, 3), (round((po - pe) / (1 - pe), 3) if pe < 1 else 1.0)


def agreement(c1, c2, dims, extra=()):
    ids = sorted(set(c1) & set(c2))
    out = {"n": len(ids)}
    sc = lambda r: "in" if r.get("scope") == "in" and r.get("kind", "fix") == "fix" else "out"
    out["scope(in/out)"] = kappa([sc(c1[i]) for i in ids], [sc(c2[i]) for i in ids])
    both = [i for i in ids if sc(c1[i]) == "in" and sc(c2[i]) == "in"]
    out["n_both_in"] = len(both)
    for d in list(dims) + list(extra):
        out[d] = kappa([str(c1[i].get(d)) for i in both], [str(c2[i].get(d)) for i in both])
    return out


def main():
    S, C = sample("issues_*.json"), load("coded/issues_*.json")
    CS, CC = sample("commits_*.json"), load("coded/commits_*.json")
    plan = json.load(open(os.path.join(V3, "sample", "PLAN.json")))
    res = {"plan": plan, "coded_issues": len(C), "coded_commits": len(CC)}
    rows = [dict(C[i], repo=i.split("#")[0], repo_kind=S[i]["repo_kind"], state=S[i]["state"]) for i in S if i in C]
    res["scope"] = dist(rows, "scope")
    res["scope_by_kind"] = {k: dist(rows, "scope", lambda r, k=k: r["repo_kind"] == k) for k in ("serving", "client")}
    IN = [r for r in rows if r.get("scope") == "in"]
    SV = [r for r in IN if r["repo_kind"] == "serving"]
    CL = [r for r in IN if r["repo_kind"] == "client"]
    res["n_in"] = {"all": len(IN), "serving": len(SV), "client": len(CL)}
    res["in_by_repo"] = dict(collections.Counter(r["repo"] for r in IN).most_common())
    for name, grp in (("serving", SV), ("client", CL), ("all", IN)):
        res[name] = {d: dist(grp, d) for d in DIMS}
    res["client"]["blame"] = dist(CL, "blame")
    # --- derived quantities used as findings
    sv_resp = [r for r in SV if r["trigger_output"] != "none"]
    res["derived"] = {
        "serving_parser_components": dist(SV, "component"),
        "serving_silent_pct": res["serving"]["loud"]["pct"].get("silent"),
        "serving_scripted": dist(SV, "scripted"),
        "serving_scripted_known": dist(SV, "scripted", lambda r: r["scripted"] != "unclear"),
        "serving_needs_specific_output": round(100 * sum(r["trigger_output"] not in ("none", "plain-call", "plain-text", "unclear") for r in SV) / max(1, len(SV)), 1),
        "serving_response_side": round(100 * len(sv_resp) / max(1, len(SV)), 1),
        "serving_stream_only": res["serving"]["delivery"]["pct"].get("stream-only"),
        "serving_stream_only_known": dist(SV, "delivery", lambda r: r["delivery"] != "unclear"),
        "serving_needs_history": res["serving"]["needs_history"]["pct"].get("True"),
        "client_needs_history": res["client"]["needs_history"]["pct"].get("True"),
        "distinct_parsers": len({r["parser"].lower() for r in SV if r.get("parser") and r["parser"].lower() != "none"}),
        "distinct_families": len({r["family"].lower() for r in SV if r.get("family") and r["family"].lower() != "none"}),
        "top_parser_share": None,
    }
    pc = collections.Counter(r["parser"].lower() for r in SV if r.get("parser") and r["parser"].lower() != "none")
    if pc:
        res["derived"]["top_parser_share"] = round(100 * pc.most_common(1)[0][1] / sum(pc.values()), 1)
        res["derived"]["parser_counts_top"] = pc.most_common(12)
        res["derived"]["parsers_with_le3"] = sum(1 for v in pc.values() if v <= 3)
    fc_ = collections.Counter(r["family"].lower() for r in SV if r.get("family") and r["family"].lower() != "none")
    res["derived"]["family_counts_top"] = fc_.most_common(12)
    # root pattern x silent, component x silent, pattern x family spread
    def xt(grp, a, b):
        t = collections.defaultdict(collections.Counter)
        for r in grp:
            t[str(r.get(a))][str(r.get(b))] += 1
        return {k: dict(v) for k, v in t.items()}
    res["x"] = {"serving_root_x_loud": xt(SV, "root_pattern", "loud"), "serving_component_x_loud": xt(SV, "component", "loud"),
                "serving_root_x_delivery": xt(SV, "root_pattern", "delivery"), "serving_symptom_x_loud": xt(SV, "symptom", "loud"),
                "serving_output_x_root": xt(SV, "trigger_output", "root_pattern"),
                "serving_request_x_root": xt(SV, "trigger_request", "root_pattern"),
                "client_root_x_loud": xt(CL, "root_pattern", "loud"), "client_blame_x_history": xt(CL, "blame", "needs_history"),
                "serving_repo_x_root": xt(SV, "repo", "root_pattern")}
    spread = collections.defaultdict(set)
    for r in SV:
        if r.get("parser") and r["parser"].lower() != "none":
            spread[r["root_pattern"]].add(r["parser"].lower())
    res["derived"]["root_pattern_parser_spread"] = {k: len(v) for k, v in sorted(spread.items(), key=lambda kv: -len(kv[1]))}
    # --- commits
    crow = [dict(CC[i], sys=i.split("@")[0], touches_test=CS[i]["touches_test"], nfiles=CS[i]["files_in_commit"]) for i in CS if i in CC]
    fixes = [r for r in crow if r.get("kind") == "fix" and r.get("scope", "in") == "in"]
    res["commits"] = {"coded": len(crow), "kind": dist(crow, "kind"), "fix_in_scope": len(fixes),
                      "by_sys": dict(collections.Counter(r["sys"] for r in fixes)),
                      "locality": dist(fixes, "locality"), "root_pattern": dist(fixes, "root_pattern"),
                      "component": dist(fixes, "component"), "delivery": dist(fixes, "delivery"),
                      "trigger_output": dist(fixes, "trigger_output"), "sibling": dist(fixes, "sibling"),
                      "touches_test": dist(fixes, "touches_test"), "needs_history": dist(fixes, "needs_history"),
                      "locality_x_root": xt(fixes, "locality", "root_pattern"),
                      "distinct_parsers": len({r["parser"].lower() for r in fixes if r.get("parser") and r["parser"].lower() != "none"})}
    # --- agreement
    C2, CC2 = load("coded2/issues2_*.json"), load("coded2/commits2_*.json")
    res["agreement_issues"] = agreement(C, C2, DIMS)
    res["agreement_commits"] = agreement(CC, CC2, [d for d in DIMS if d != "loud"], extra=("locality",))
    json.dump(res, open(os.path.join(HERE, "results.json"), "w"), indent=1, ensure_ascii=False)
    # --- tables.md
    L = ["# Study v3 tables (generated by analyze.py)\n",
         f"Issues coded: {len(C)} (sample {plan['issue_sample']}); in scope {len(IN)} = serving {len(SV)} + client {len(CL)}.",
         f"Fix commits coded: {len(crow)}; in-scope fixes {len(fixes)}.\n"]
    def tab(title, d, top=14):
        L.append(f"### {title} (n={d['n']})\n\n| code | n | % |\n|---|---:|---:|")
        for k, v in list(d["counts"].items())[:top]:
            L.append(f"| {k} | {v} | {d['pct'][k]} |")
        L.append("")
    tab("Scope of sampled issues", res["scope"])
    for d in DIMS:
        tab(f"Serving-side: {d}", res["serving"][d])
    for d in DIMS + ["blame"]:
        tab(f"Client-side: {d}", res["client"][d])
    for d in ("kind", "locality", "root_pattern", "component", "touches_test", "sibling"):
        tab(f"Fix commits: {d}", res["commits"][d])
    L.append("### Inter-coder agreement (percent agreement, Cohen's kappa)\n\n| dimension | issues | commits |\n|---|---|---|")
    for d in ["scope(in/out)"] + DIMS + ["locality"]:
        L.append(f"| {d} | {res['agreement_issues'].get(d)} | {res['agreement_commits'].get(d)} |")
    L.append(f"\nissues double-coded {res['agreement_issues']['n']} (both in scope {res['agreement_issues']['n_both_in']}); "
             f"commits {res['agreement_commits']['n']} (both in scope {res['agreement_commits']['n_both_in']})")
    open(os.path.join(HERE, "tables.md"), "w").write("\n".join(L) + "\n")
    print("\n".join(L[:4]))
    print(json.dumps(res["derived"], indent=1)[:1800])
    print("agreement issues:", res["agreement_issues"])
    print("agreement commits:", res["agreement_commits"])


if __name__ == "__main__":
    main()
