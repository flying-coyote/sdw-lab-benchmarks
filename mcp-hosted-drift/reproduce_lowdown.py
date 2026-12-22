"""Part A method check: rebuild Lowdown's published November 2026 counts from its public daily files.
Written from the published rule text (scanner/RADAR.md) and the monthly report's method note; no Lowdown code is run.
Usage: python3 -I reproduce_lowdown.py OBS_DIR RADAR_DIR   (daily *.csv.gz files from PetShopBros/lowdown-data)
"""
import csv, gzip, glob, json, os, re, sys, collections as C
obs, radar = sys.argv[1:3]
H = re.compile(r'[0-9a-f]{64}'); V = re.compile(r'[0-9A-Za-z.+_!~-]{1,64}')
ok = lambda s, r: s if isinstance(s, str) and r.fullmatch(s) else None
month, series = {}, C.defaultdict(dict)
for f in sorted(glob.glob(obs + '/*.csv.gz')):
    rows = sorted(csv.DictReader(gzip.open(f, 'rt', newline='')), key=lambda r: int(r['id']))
    for r in rows:
        s = r['source']
        if s == 'scanner_declared': continue
        m = json.loads(r['metadata'] or '{}'); day = r['observed_at'][:10]; u = m.get('remote_url')
        if day[:7] == '2026-11':                       # count 1: any change in the month
            t = month.setdefault(r['target_id'], {'src': None, 'rem': {}}); t['src'] = s
            h = ok(m.get('tool_set_hash'), H)
            if r['reached_level'] == '2' and h and u:
                x = t['rem'].setdefault(u, [h, 0, False]); x[1] += 1
                if x[0] != h: x[0], x[2] = h, True
        if s == 'scanner' and r['reached_level'] == '2': # counts 2 and 3: rules R1, R2, R3 on the fixed sample
            sh, dh = ok(m.get('schema_hash'), H), ok(m.get('desc_hash'), H)
            if sh and dh:
                tc = m.get('tool_count')
                p = (r['observed_at'], sh, dh, ok(m.get('names_hash'), H), ok(m.get('server_version'), V), int(tc) if tc is not None else None)
                d = series[(r['target_id'], u)]
                if day not in d or d[day][0] <= p[0]: d[day] = p
el, ch = C.Counter(), C.Counter()
for t in month.values():
    if any(x[1] >= 2 for x in t['rem'].values()):
        el[t['src']] += 1; ch[t['src']] += any(x[2] for x in t['rem'].values())
same = lambda a, b: a[1:3] == b[1:3] and (a[3] is None or b[3] is None or a[3] == b[3])
mine = set()
for (tid, _), d in series.items():
    ds = sorted(d); P = [d[k] for k in ds]; st = 0
    for i in range(1, len(P)):
        a, b = P[i-1], P[i]
        if same(a, b): st += 1; continue
        if i + 1 < len(P) and same(b, P[i+1]):
            if a[3] and b[3] and a[3] != b[3] and None not in (a[5], b[5]) and b[5] < a[5]: mine.add((ds[i], 'R3', tid[4:]))
            if st >= 7: mine.add((ds[i], 'R2' if a[4] and a[4] == b[4] else 'R1', tid[4:]))
        st = 0
pub = set()
for f in glob.glob(radar + '/*.csv.gz'):
    for r in csv.DictReader(gzip.open(f, 'rt', newline='')):
        if r['rule_id'][0] == 'R': pub.add((r['day'], r['rule_id'][:2], r['subject']))
nov = lambda S: {x for x in S if x[0][:7] == '2026-11'}
a, b = nov(mine), nov(pub); k = lambda S: dict(sorted(C.Counter(x[1] for x in S).items()))
# Beyond the published counts: how many November changes the seven-quiet-comparisons condition leaves out
x = C.Counter(); servers = set()
for (tid, _), d in series.items():
    ds = sorted(d); P = [d[k] for k in ds]; st = 0
    for i in range(1, len(P)):
        if same(P[i-1], P[i]): st += 1; continue
        if ds[i][:7] == ds[i-1][:7] == '2026-11':
            if i + 1 < len(P) and same(P[i], P[i+1]): x['confirmed_changes'] += 1; x['confirmed_after_fewer_than_7_quiet'] += st < 7; servers.add(tid)
            else: x['changed_again_at_next_read' if i + 1 < len(P) else 'no_later_read'] += 1
        st = 0
out = {'changed_in_month': {s: [ch[s], el[s]] for s in el}, 'published_fixed_sample': [2251, 5763],
       'rules_rebuilt': k(a), 'rules_in_public_files': k(b), 'published': {'R2': 1243, 'R1+R2': 1688, 'R1+R2+R3': 1816},
       'records_matching': len(a & b), 'only_rebuilt': len(a - b), 'only_public': len(b - a),
       'without_the_quiet_week': dict(x) | {'servers_with_a_confirmed_change': len(servers)}}
print(json.dumps(out, indent=1))
