"""Planning check: what would a slower schedule miss? Re-reads Lowdown's public daily fingerprints as if we had looked
less often than daily. Contacts no server, reads no version field, and is not a scored result.

Pool: fixed-sample servers that listed tools on each of the DAYS files before the window, one per web host, site and
publisher, in pick_sample.py's order. Every schedule covers the same 29 days, first and last day included, and is
compared with the daily reads of the same servers. Results are averaged over windows that start on each day of a week.
After a missed read, the next good one is compared with the last good one, as the plan does.

Usage: python3 -I cadence_check.py OBS_DIR FIRST_DAY [--starts 7] [--steady 7]
"""
import argparse, collections as C, csv, datetime as dt, glob, gzip, json, re, statistics as st, sys
from pathlib import Path
from urllib.parse import urlsplit
sys.path.insert(0, str(Path(__file__).resolve().parent))
from pick_sample import order, publisher, site, usable
H = re.compile(r'[0-9a-f]{64}')


def load(obs, days, need_all=True):
    out, at = C.defaultdict(dict), {}
    have = {re.search(r'\d{4}-\d\d-\d\d', f)[0]: f for f in glob.glob(obs + '/*.gz')}
    miss = [d for d in days if d not in have]
    if miss and need_all: raise SystemExit(f'missing daily files: {miss}')
    for i, d in enumerate(days):
        if d in miss: continue
        for r in csv.DictReader(gzip.open(have[d], 'rt', newline='')):
            if r['source'] != 'scanner' or r['reached_level'] != '2' or not r['target_id'].startswith('mcp:'): continue
            m = json.loads(r['metadata'] or '{}'); fp = tuple(m.get(k) or '' for k in ('schema_hash', 'desc_hash', 'names_hash'))
            k = (r['target_id'][4:], m.get('remote_url') or '')
            if all(H.fullmatch(x) for x in fp) and at.get((k, i), '') <= r['observed_at']: out[k][i], at[(k, i)] = fp, r['observed_at']   # a day can hold two runs
    return out


def pool(data, steady):
    hosts, pubs, out = set(), set(), []
    for k in sorted((k for k, v in data.items() if all(i in v for i in range(steady))), key=lambda k: order(k[0] + k[1])):
        if not usable(k[1]): continue
        s, p = site(urlsplit(k[1]).hostname.lower()), publisher(k[0])
        if s in hosts or p in pubs: continue
        hosts.add(s); pubs.add(p); out.append(k)
    return out


def reads(series, at):
    """The good reads a schedule would have had: (day, fingerprint)."""
    return [(i, series[i]) for i in at if i in series]


def changes(rs): return [(a[0], b[0]) for a, b in zip(rs, rs[1:]) if a[1] != b[1]]


SCHEDULES = {'daily': range(29), 'every 2 days': range(0, 29, 2), 'twice a week': (0, 3, 7, 10, 14, 17, 21, 24, 28), 'weekly': range(0, 29, 7),
             'every 2 weeks': range(0, 29, 14), 'start and end': (0, 28)}


def check(P, data, first, at):
    """One schedule on one 29-day window, against the daily reads of the same servers."""
    c = C.Counter()
    for key in P:
        full = reads(data[key], range(first, first + 29)); daily = changes(full); rs = reads(data[key], [first + x for x in at]); mine = changes(rs)
        c['servers'] += len(rs) >= 2; c['changed'] += bool(mine); c['changes'] += len(mine); c['daily_changed'] += bool(daily); c['daily_changes'] += len(daily)
        several = [sum(a <= x and y <= b for x, y in daily) > 1 for a, b in mine]          # did daily reads show more than one change in between?
        c['first_mixed'] += bool(several[:1] and several[0]); c['has_a_single'] += False in several
    return c


def main():
    a = argparse.ArgumentParser(); a.add_argument('obs'); a.add_argument('first'); a.add_argument('--starts', type=int, default=7); a.add_argument('--steady', type=int, default=7); a = a.parse_args()
    lo = dt.date.fromisoformat(a.first) - dt.timedelta(days=a.steady); days = [(lo + dt.timedelta(days=i)).isoformat() for i in range(a.steady + a.starts + 28)]
    data = load(a.obs, days); got = {k: [] for k in SCHEDULES}; kinds = C.Counter(); sizes = []
    for o in range(a.starts):                                          # one window per starting weekday
        shifted = {k: {i - o: f for i, f in v.items() if i >= o} for k, v in data.items()}
        P = pool(shifted, a.steady); sizes.append(len(P))
        for k, at in SCHEDULES.items(): got[k].append(check(P, shifted, a.steady, at))
        for key in P:
            fps = [f for _, f in reads(shifted[key], range(a.steady, a.steady + 29))]; n = sum(x != y for x, y in zip(fps, fps[1:]))
            if n: kinds['changed'] += 1; kinds['one change'] += n == 1; kinds['7 or more'] += n >= 7; kinds['ends where it started'] += fps[0] == fps[-1]
    print(json.dumps(dict(first_days=[days[a.steady], days[a.steady + a.starts - 1]], servers_per_window=[min(sizes), max(sizes)])))
    for k, at in SCHEDULES.items():
        m = lambda f: round(st.mean(100 * f(c) for c in got[k]), 1)
        print(json.dumps({'schedule': k, 'reads': len(at), 'servers_changed_pct': m(lambda c: c['changed'] / c['servers']), 'range': [round(f(100 * c['changed'] / c['servers'] for c in got[k]), 1) for f in (min, max)],
                          'changed_servers_caught_pct': m(lambda c: c['changed'] / c['daily_changed']), 'separate_changes_caught_pct': m(lambda c: c['changes'] / c['daily_changes']),
                          'first_change_mixes_several_pct': m(lambda c: c['first_mixed'] / c['changed']), 'servers_with_a_single_change_seen_alone_pct': m(lambda c: c['has_a_single'] / c['servers']),
                          'servers_whose_first_change_is_single_pct': m(lambda c: (c['changed'] - c['first_mixed']) / c['servers'])}))
    print(json.dumps({k: round(100 * v / kinds['changed'], 1) for k, v in kinds.items()} | {'of_changed_servers': 'percent'}))


if __name__ == '__main__': main()
