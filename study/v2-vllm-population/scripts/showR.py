import json, re, sys
path, start, end = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
maxb = int(sys.argv[4]) if len(sys.argv) > 4 else 700
d = json.load(open(path))
if start == 0:
    print("TOTAL", len(d), "KEYS", sorted(d[0].keys()))
ENV = re.compile(r"### (Your current environment|Environment).*?(?=### .{0,4}Describe the bug|\Z)", re.S)
BOILER = re.compile(r"### Before submitting a new issue.*", re.S)
for i, x in enumerate(d[start:end], start):
    b = x.get("body") or ""
    b2 = BOILER.sub("", ENV.sub("[env]\n", b, count=1))
    b2 = re.sub(r"\n\s*\n+", "\n", b2).strip()
    print("=" * 60)
    print("#%d %s labels=%s" % (i, x.get("ref"), x.get("labels")))
    print("TITLE:", x.get("title"))
    print(b2[:maxb])
