"""Part A scorer for the hosted MCP drift plan (draft, not frozen). Answers Q1 and Q2 from Lowdown's public daily files.

Settled change: definition differs from the previous good read AND the next good read shows the same new definition.
Gap change: more than one day between the two reads around it (or before the confirming read); counted apart.
Silent by server version: serverInfo version present and identical before and after.
Silent by registry version: registry version present and identical on the read before and the confirming read after.
Headline unit: servers. A server with several addresses counts once.

Usage: python3 -I score_part_a.py OBS_DIR FIRST_DAY LAST_DAY [--check]
--check prints coverage only and hides every version result, for use before the freeze.
"""
import csv, datetime as dt, glob, gzip, json, math, re, sys, collections as C
HEX = re.compile(r'[0-9a-f]{64}')
hx = lambda s: s if isinstance(s, str) and HEX.fullmatch(s) else None
day = dt.date.fromisoformat
same = lambda a, b: a['s'] == b['s'] and a['d'] == b['d'] and (not a['n'] or not b['n'] or a['n'] == b['n'])


def wilson(k, n, z=1.96):
    if not n: return None
    p, d = k / n, 1 + z * z / n
    c, h = p + z * z / 2 / n, z * math.sqrt(p * (1 - p) / n + z * z / 4 / n / n)
    return [k, n, round(100 * p, 1), round(100 * (c - h) / d, 1), round(100 * (c + h) / d, 1)]


def load(obs, first, last):
    """One read per server address per day (the last good one); one extra day at the end to confirm changes."""
    S, end = C.defaultdict(dict), (day(last) + dt.timedelta(days=1)).isoformat()
    for f in sorted(glob.glob(obs + '/*.csv.gz')):
        if not first <= f[-17:-7] <= end: continue
        for r in csv.DictReader(gzip.open(f, 'rt', newline='')):
            if r['source'] != 'scanner' or r['reached_level'] != '2': continue
            m = json.loads(r['metadata'] or '{}'); s, d = hx(m.get('schema_hash')), hx(m.get('desc_hash'))
            if not (s and d): continue
            k, D = (r['target_id'], m.get('remote_url')), r['observed_at'][:10]
            p = dict(at=r['observed_at'], s=s, d=d, n=hx(m.get('names_hash')), v=m.get('server_version') or None, r=m.get('registry_version') or None)
            if D not in S[k] or S[k][D]['at'] <= p['at']: S[k][D] = p
    return S


def score(S, last):
    elig, srv, n = set(), C.defaultdict(C.Counter), C.Counter()
    for (sid, _), reads in S.items():
        ds = sorted(reads)
        if sum(x <= last for x in ds) >= 2: elig.add(sid)
        for a, b, c in zip(ds, ds[1:], ds[2:] + [None]):
            if b > last or same(reads[a], reads[b]): continue
            if c is None: n['no_later_read'] += 1; continue
            if not same(reads[b], reads[c]): n['not_settled'] += 1; srv[sid]['not_settled'] += 1; continue
            if (day(b) - day(a)).days > 1 or (day(c) - day(b)).days > 1: n['gap'] += 1; srv[sid]['gap'] += 1; continue
            A, B, K = reads[a], reads[b], reads[c]; n['settled'] += 1; srv[sid]['settled'] += 1
            sv, rg = bool(A['v']) and A['v'] == B['v'], bool(A['r']) and A['r'] == K['r']
            n['no_server_version'] += not (A['v'] and B['v'])
            for name, hit in (('silent_server', sv), ('silent_registry', rg), ('silent_both', sv and rg)):
                n[name] += hit; srv[sid][name] += hit
    ch = [s for s in srv if srv[s]['settled']]
    has = lambda k: sum(srv[s][k] > 0 for s in ch)
    pub = C.Counter(s.split('/')[0] for s in ch)
    out = dict(eligible=len(elig), changed_servers=wilson(len(ch), len(elig)), changes=dict(n), publishers=len(pub),
               largest_publisher_servers=max(pub.values(), default=0))
    a, b = wilson(has('silent_server'), len(ch)), wilson(has('silent_registry'), len(ch))
    if ch:
        out.update(Q1_silent_by_server_version=a, Q2_silent_by_registry_version=b, silent_by_both=wilson(has('silent_both'), len(ch)),
                   H1='holds' if a[0] * 2 > a[1] else 'wrong', H2='holds' if abs(a[0] - b[0]) * 10 >= len(ch) else 'wrong')
    return out


if __name__ == '__main__':
    R = score(load(*sys.argv[1:4]), sys.argv[3])
    if '--check' in sys.argv:
        R = {k: v for k, v in R.items() if k in ('eligible', 'changed_servers', 'publishers', 'largest_publisher_servers')} | {
            'changes': {k: v for k, v in R['changes'].items() if k in ('settled', 'not_settled', 'gap', 'no_later_read')}}
    print(json.dumps(R, indent=1))
