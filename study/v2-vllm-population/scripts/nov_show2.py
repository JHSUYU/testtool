# usage: nov_show2.py SNAPDIR MAXLEN substr[::rootsubstr] ...   -- show examples for candidates whose component contains substr
import json,sys,collections
d=sys.argv[1]; mx=int(sys.argv[2])
c=json.load(open(d+'/fe_bugs_conservative.json')); b=json.load(open(d+'/fe_bugs.json'))
idx=collections.defaultdict(list)
for x in b: idx[(x['component'],x['family'])].append(x)
for a in sys.argv[3:]:
    cs,_,rs=a.partition('::')
    for x in c:
        if cs in x['component'] and rs in x['root_cause']:
            print('##',x['component'],'|',x['root_cause'],'|',x['backends'])
            for f in x['families']:
                for dd in idx[(x['component'],f)]:
                    print('    ',f,dd['path'],dict(dd['symptoms']),[s[:60] for s in dd['chunk_dependent']][:3])
                    for e in dd['examples'][:1]:
                        e={k:v for k,v in e.items() if k not in('backend','knob','reasoning') or v}
                        print('        ',json.dumps(e)[:mx])
