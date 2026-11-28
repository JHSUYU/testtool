import json,sys,collections
c=json.load(open('/bulk/agent-serving/cp/fe_bugs_conservative.json'))
b=json.load(open('/bulk/agent-serving/cp/fe_bugs.json'))
idx=collections.defaultdict(list)
for x in b: idx[(x['component'],x['family'])].append(x)
sel=set(int(a) for a in sys.argv[2:]) if len(sys.argv)>2 else None
full=sys.argv[1]=='full'
for i,x in enumerate(c):
    if sel is not None and i not in sel: continue
    print(i,'|',x['component'],'|',x['root_cause'])
    for f in x['families']:
        for d in idx[(x['component'],f)]:
            print('    ',f,d['path'],'sym=',dict(d['symptoms']),'chunkdep=',d['chunk_dependent'])
            if full:
                for e in d['examples'][:2]:
                    print('        ',json.dumps(e)[:700])
