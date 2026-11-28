# classify candidates by chunk dependence: usage nov_chunk.py SNAPDIR
import json,sys,re,collections
d=sys.argv[1]
c=json.load(open(d+'/fe_bugs_conservative.json')); b=json.load(open(d+'/fe_bugs.json'))
idx=collections.defaultdict(list)
for x in b: idx[(x['component'],x['family'])].append(x)
def klass(x):
    ents=[e for f in x['families'] for e in idx[(x['component'],f)]]
    if not ents: return 'NOENTRY'
    if any(e['path']!='stream' for e in ents): return 'has-nonstream'
    modes=set(); allcd=True
    for e in ents:
        cd=e['chunk_dependent']
        syms=set(e['symptoms'])
        covered=set()
        for s in cd:
            m=re.match(r"(.+?) only with chunking \[(.*)\]",s)
            covered.add(m.group(1)); modes|=set(re.findall(r"'(\w+)'",m.group(2)))
        if syms-covered: allcd=False
    if not allcd: return 'stream-all-chunkings'
    if modes<={'sall'}: return 'sall-only'
    if 's1' not in modes: return 'multitoken-only'
    return 'stream-incl-s1'
if __name__=='__main__':
    for x in c:
        print(klass(x),'|',x['component'],'|',x['root_cause'])
