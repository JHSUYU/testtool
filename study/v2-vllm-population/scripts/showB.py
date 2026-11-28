import json, re, sys
path, start, end = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
maxb = int(sys.argv[4]) if len(sys.argv) > 4 else 100000
d = json.load(open(path))
BOILER = re.compile(r"### Before submitting a new issue.*", re.S)
ENV = re.compile(r"### (Your current environment|Environment).*?(?=### .{0,4}Describe the bug)", re.S)
for i, x in enumerate(d[start:end], start):
    b = x.get("body") or ""
    b = ENV.sub("[env stripped]\n", b, count=1)
    b = BOILER.sub("", b)
    print("=" * 80)
    print("#%d ref=%s state=%s created=%s labels=%s" % (i, x.get("ref"), x.get("state"), x.get("created"), x.get("labels")))
    print("TITLE:", x.get("title"))
    print(b[:maxb])
