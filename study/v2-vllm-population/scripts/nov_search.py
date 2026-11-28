# usage: nov_search.py [-b N] [-t] regex1 [regex2 ...]   (AND of case-insensitive regexes over title+body; -t = title only for first regex)
import json,re,sys
args=sys.argv[1:]
ctx=0; title_only=False
while args and args[0] in('-b','-t'):
    if args[0]=='-b': ctx=int(args[1]); args=args[2:]
    else: title_only=True; args=args[1:]
pool=json.load(open('/bulk/agent-serving/issues2/raw/vllm_bug_2026-05_11.json'))
coded=set()
for f in ('codedA','codedB'):
    for x in json.load(open('/bulk/agent-serving/issues2/%s.json'%f)): coded.add(x['ref'])
rs=[re.compile(a,re.I) for a in args]
n=0
for it in pool:
    t=it.get('title') or ''; b=it.get('body') or ''
    txt=t+'\n'+b
    ok=True
    for i,r in enumerate(rs):
        if not r.search(t if (title_only and i==0) else txt): ok=False;break
    if not ok: continue
    n+=1
    ref='vllm#%s'%it['number']
    print(ref,'C' if ref in coded else '-',it.get('state'),'|',t[:150])
    if ctx:
        for r in rs:
            for m in list(r.finditer(b))[:2]:
                s=max(0,m.start()-ctx); e=min(len(b),m.end()+ctx)
                print('      ...',b[s:e].replace('\n',' ')[:2*ctx+80])
print('total',n)
