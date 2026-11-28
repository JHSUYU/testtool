import json, re, sys
src, a, b = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
d = json.load(open(src))
for i, x in enumerate(d[a:b], start=a):
    body = x['body'] or ''
    body = re.sub(r'<details>.*?</details>', '[env]', body, flags=re.S)
    body = re.sub(r'<details>.*', '[env-trunc]', body, flags=re.S) if body.count('<details>') else body
    body = re.sub(r'### Before submitting a new issue.*', '', body, flags=re.S)
    body = re.sub(r'\n\s*\n+', '\n', body)
    print('=====', i, x['ref'], x['state'], '|', x['title'])
    print(body[:2600])
    print()
