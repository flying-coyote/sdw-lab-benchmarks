import json,sys,statistics as st,collections
m=sys.argv[1];G=collections.defaultdict(list)
for l in open(f'probe_{m}.jsonl'):
    d=json.loads(l)
    if d.get('err'): G[(d['hunt'],d['level'],d['step'],'ERR')].append(d['wall_s']);continue
    G[(d['hunt'],d['level'],d['step'])].append(d)
for k,v in G.items():
    if k[-1]=='ERR': print(k,'CONTEXT OVERFLOW n=',len(v));continue
    w=[x['wall_s'] for x in v]
    print(k,'n',len(w),'wall',[round(x) for x in w],'mean',round(st.mean(w)),'sd',round(st.pstdev(w)),'ptok',v[0]['prompt_eval_count'],'out',[x['eval_count'] for x in v],'decode tok/s',round(st.mean(x['eval_count']/x['eval_s'] for x in v if x.get('eval_s'))) if v[0].get('eval_s') else '')
