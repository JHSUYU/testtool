# usage: nov_body.py MAXCHARS num [num...]  -- print issue title + body (env block stripped) from the pool
import json,re,sys
mx=int(sys.argv[1]); nums=set(int(a) for a in sys.argv[2:])
pool=json.load(open('/bulk/agent-serving/issues2/raw/vllm_bug_2026-05_11.json'))
for it in pool:
    if it['number'] in nums:
        b=it.get('body') or ''
        i=b.find('Describe the bug')
        if i>0: b=b[i:]
        b=re.sub(r'\n\s*\n','\n',b)
        print('=====','vllm#%s'%it['number'],it.get('state'),'|',it.get('title'))
        print(b[:mx])
