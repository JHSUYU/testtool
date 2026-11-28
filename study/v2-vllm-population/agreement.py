"""Inter-coder agreement (Cohen's kappa) between coding.json (coder 1) and coding2.json (blind coder 2)."""
import json, collections
a = {(r["file"], r["id"]): r for r in json.load(open("coding.json"))}
b = {(r["file"], str(r["id"])): r for r in json.load(open("coding2.json"))}
keys = [k for k in b if k in a]
print("records in both:", len(keys), "of", len(b))
def kappa(x, y):
    n = len(x); po = sum(1 for i in range(n) if x[i] == y[i]) / n
    cx, cy = collections.Counter(x), collections.Counter(y)
    pe = sum(cx[k] * cy[k] for k in set(cx) | set(cy)) / n / n
    return po, (po - pe) / (1 - pe) if pe < 1 else 1.0
silent = lambda v: "silent" if str(v).startswith("silent") else "not-silent"
dims = ["location", "boundary", "needs_multi_turn", "needs_model_behaviour", "needs_fault", "needs_streaming", "needs_second_model", "impact"]
print(f"{'dimension':28s} agree  kappa")
for d in dims:
    x, y = [str(a[k][d]) for k in keys], [str(b[k][d]) for k in keys]
    po, ka = kappa(x, y); print(f"{d:28s} {po:5.1%}  {ka:.2f}")
x, y = [silent(a[k]["impact"]) for k in keys], [silent(b[k]["impact"]) for k in keys]
po, ka = kappa(x, y); print(f"{'impact: silent vs not':28s} {po:5.1%}  {ka:.2f}")
x = [str(a[k]["needs_model_behaviour"] not in ("none",)) for k in keys]; y = [str(b[k]["needs_model_behaviour"] not in ("none",)) for k in keys]
po, ka = kappa(x, y); print(f"{'model behaviour: any vs none':28s} {po:5.1%}  {ka:.2f}")
for d in ("location", "needs_multi_turn"):
    print(d, "confusion (coder1 -> coder2):", dict(collections.Counter((str(a[k][d]), str(b[k][d])) for k in keys if str(a[k][d]) != str(b[k][d]))))
# headline shares under coder 2 on the same 60
n = len(keys)
for name, f in (("interaction", lambda r: r["location"] == "interaction"), ("multi-turn", lambda r: r["needs_multi_turn"] is True),
                ("silent", lambda r: str(r["impact"]).startswith("silent")), ("fault", lambda r: r["needs_fault"] is True),
                ("second model", lambda r: r["needs_second_model"] is True), ("model behaviour", lambda r: r["needs_model_behaviour"] not in ("none", "unclear"))):
    print(f"{name:16s} coder1 {sum(f(a[k]) for k in keys)/n:5.1%}   coder2 {sum(f(b[k]) for k in keys)/n:5.1%}")
