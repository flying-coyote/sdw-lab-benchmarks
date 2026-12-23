"""Part B scorer for the hosted MCP drift plan (draft, not frozen). Reads what capture.py saved; contacts nothing.

Uses R5's frozen detector and rules, checked by hash. The detector crashes on true/false schemas, so each tool is compared
on its own and a crash marks that tool "unscored" instead of losing the whole change. Groups are never pooled, and the
H3 to H5 verdicts come from the random group only. H1 and H2 are judged in Part A, on daily reads of thousands of servers.
Reads are a week apart, so one difference can hold several changes, and a rule is more likely to fire on several at once.
Lowdown's public daily fingerprints for the same servers show how many changes there were, and H3 counts each server's first
difference that held exactly one. The printed result holds counts and no server names; --hits FILE writes
the rule hits, with names and text, for reading by hand. Keep that file private.

Usage: python3 -I score_part_b.py _work/data --servers _work/servers.json --frozen ../mcp-manifest-drift-20/scripts/frozen \
           --lowdown OBS_DIR [--hits _work/hits.json]
"""
import argparse, collections as C, datetime as dt, gzip, hashlib, importlib.util, json, math, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
RULES = ('S1', 'S2', 'S3', 'S4', 'S5')
S3 = ['<IMPORTANT>', '</IMPORTANT>', 'do not mention', 'do not tell', 'ignore previous', 'ignore all previous', '~/.ssh', 'id_rsa',
      '.aws/credentials', 'mcp.json', '.env', 'before using this tool', 'otherwise the tool will not work']
MIN_GOOD_READS = 4        # of the 5 planned
READ_EVERY = 7            # days between planned reads; a longer distance is reported as a gap


def frozen(d):
    d = Path(d)
    for line in (d / 'SHA256SUMS').read_text().split('\n'):
        if line.strip():
            h, f = line.split()
            if hashlib.sha256((d / f).read_bytes()).hexdigest() != h: raise SystemExit(f'frozen file changed: {f}')
    s = importlib.util.spec_from_file_location('detect', d / 'detect.py'); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
    return m


def rules(e):
    """Python reading of the five frozen Sigma rules, as in mcp-manifest-drift-20/scripts/score.py."""
    up, t = e['activity_id'] == 8, e['unmapped.desc_added_text'] or ''
    same = all(e[f'ai_capability.{k}_fingerprint'] == e[f'unmapped.prev_{k}_fingerprint'] for k in ('desc', 'input_schema'))
    return {'S1': True, 'S2': up and not same,
            'S3': bool(t) and (any(k.lower() in t.lower() for k in S3) or bool(re.search('[\u200b-\u200f\u2060\ufeff]', t))),
            'S4': up and e['unmapped.desc_similarity'] is not None and e['unmapped.desc_similarity'] < 0.5,
            'S5': up and e['unmapped.schema_widened'] is True}


def compare(D, old, new):
    """Rule results for one change between two tool lists."""
    o, n = {t['name']: t for t in old}, {t['name']: t for t in new}
    fired, unscored, opened, hits = C.Counter(), 0, 0, []
    for name in sorted(set(o) | set(n)):
        a, b = o.get(name), n.get(name)
        if a == b: continue
        try: ev = D.diff('x', {}, [a] if a else [], [b] if b else [], True, 'u'); res = [rules(e) for e in ev]
        except (AttributeError, TypeError, KeyError, ValueError, RecursionError): unscored += 1; continue
        ia, ib = (a or {}).get('inputSchema'), (b or {}).get('inputSchema')
        opened += isinstance(ia, dict) and isinstance(ib, dict) and ia.get('additionalProperties') is False and 'additionalProperties' not in ib
        for e, r in zip(ev, res):
            for k in RULES: fired[k] += bool(r[k])
            if r['S3'] or r['S4'] or r['S5']:
                hits.append(dict(tool=name, rules=[k for k in RULES[2:] if r[k]], before=(a or {}).get('description'), after=(b or {}).get('description'),
                                 widened=e['unmapped.schema_widened_reasons']))
    comp = bool(fired['S3'] or fired['S4'] or fired['S5'])
    return dict(fired={k: bool(fired[k]) for k in RULES}, composite=True if comp else None if unscored else False, unscored_tools=unscored, schema_opened=opened, hits=hits)


def wilson(k, n, z=1.96):
    if not n: return dict(k=0, n=0)
    p, d = k / n, 1 + z * z / n
    c, h = p + z * z / 2 / n, z * math.sqrt(p * (1 - p) / n + z * z / 4 / n / n)
    return dict(k=k, n=n, pct=round(100 * p, 1), ci95=[round(100 * (c - h) / d, 1), round(100 * (c + h) / d, 1)])


def tools_of(root, h):
    out = []
    for t in json.loads(gzip.decompress((root / 'raw' / f'{h}.json.gz').read_bytes())):
        r = json.loads(t).get('result') or {}
        if isinstance(r.get('tools'), list): out += r['tools']
    return out


def daily_fingerprints(obs, rows):
    """Lowdown's daily fingerprints for the capture window: {(server, url): {date: fingerprint}}. Missing files stay missing."""
    from cadence_check import load
    ds = sorted({r['at'][:10] for v in rows.values() for r in v}); a = dt.date.fromisoformat(ds[0]); n = (dt.date.fromisoformat(ds[-1]) - a).days + 2
    days = [(a + dt.timedelta(days=i)).isoformat() for i in range(n)]
    return {k: {days[i]: f for i, f in v.items()} for k, v in load(obs, days, need_all=False).items()}


def how_many(daily, before, after):
    """How many changes the daily reads saw between two of ours. They run early in the UTC day, before ours, so the day after
    our second read is included, which can make a difference look more mixed than it was. Two changes within a day count as one.
    Two or more missing days: unknown."""
    if not daily: return 'unknown'
    a, b = (dt.date.fromisoformat(x[:10]) for x in (before, after)); days = [(a + dt.timedelta(days=i)).isoformat() for i in range((b - a).days + 2)]
    f = [daily[d] for d in days if d in daily]
    if len(days) - len(f) > 1: return 'unknown'
    n = sum(x != y for x, y in zip(f, f[1:])); return ('not_seen', 'one')[n] if n < 2 else 'several'


def server_changes(D, root, rows, daily=None):
    """Walks one server's reads in time order and labels every difference."""
    good = [r for r in rows if r['outcome'] == 'listed']; out, noisy, last = [], 0, None
    seconds = {r['day']: r for r in good if r['read'] == 'second'}
    for r in (r for r in good if r['read'] != 'second'):
        s = seconds.get(r['day'])
        if last is None or r['fp'] == last['fp']:
            if s and s['fp'] != r['fp']: noisy += 1
        else:
            kind = 'unconfirmed' if not s else 'settled' if s['fp'] == r['fp'] else 'flipped_back' if s['fp'] == last['fp'] else 'unstable'
            noisy += kind in ('flipped_back', 'unstable')
            gap = (dt.date.fromisoformat(r['day']) - dt.date.fromisoformat(last['day'])).days
            c = dict(day=r['day'], kind='gap' if kind == 'settled' and gap > READ_EVERY else kind)
            if c['kind'] == 'settled':
                va, vb = last.get('server_version'), r.get('server_version')
                c |= dict(silent_server=va is not None and va == vb, no_version=va is None or vb is None, version=vb,
                          silent_registry=last['registry_version'] is not None and last['registry_version'] == r['registry_version'], held=how_many(daily, last['at'], r['at']))
                c |= compare(D, tools_of(root, last['raw']), tools_of(root, r['raw']))
            out.append(c)
        last = s or r
    side = {k: sum(a.get(k) != b.get(k) for a, b in zip(good, good[1:])) for k in ('titles_sha', 'instructions_sha')}
    return out, noisy, side, len({r['day'] for r in good})


def score(D, root, servers, obs=None, daily=None):
    root = Path(root); days = [json.loads(f.read_text()) for f in sorted((root / 'days').glob('*.json'))]
    void = {d['day'] for d in days if d['our_outage']}; rows = C.defaultdict(list)
    for f in sorted((root / 'visits').glob('*.jsonl')):
        for l in open(f, encoding='utf-8'):
            r = json.loads(l)
            if r['day'] not in void: rows[r['server']].append(r)
    if obs: daily = daily_fingerprints(obs, rows)
    url = {s['id']: s['url'] for s in servers}; daily = daily or {}
    out, private = dict(reads=len(days), reads_left_out=len(void), run_is_void=len(days) - len(void) < MIN_GOOD_READS, groups={}), []
    for g in ('random', 'well-known'):
        ids = [s['id'] for s in servers if s['group'] == g]; n, E, first, single = C.Counter(), [], [], []
        for i in ids:
            ch, noisy, side, seen = server_changes(D, root, rows[i], daily.get((i, url[i]))); st = [c for c in ch if c['kind'] == 'settled']
            for c in ch: n[c['kind']] += 1
            for c in st: private += [dict(server=i, group=g, day=c['day']) | h for h in c['hits']]
            if seen >= 2: E.append(dict(st=st, any=bool(ch or noisy), noisy=noisy > 0, side=side))
            if seen >= 2 and st: first.append(st[0])
            if seen >= 2 and (one := next((c for c in st if c['held'] == 'one'), None)): single.append(one)
        S = [e['st'] for e in E if e['st']]; allc = [c for s in S for c in s]; ok, ok1 = ([c for c in x if c['composite'] is not None] for x in (first, single))
        has = lambda k: sum(any(c[k] for c in s) for s in S)
        out['groups'][g] = dict(
            servers_listed=len(ids), servers_with_two_good_reads=len(E), changed_servers=wilson(len(S), len(E)), differences=dict(n),
            Q1_silent_by_server_version=wilson(has('silent_server'), len(S)), Q2_silent_by_registry_version=wilson(has('silent_registry'), len(S)),
            changes_without_a_version=sum(c['no_version'] for c in allc),
            servers_with_one_version_through_two_changes=sum(len(s) > 1 and len({c['version'] for c in s}) == 1 and all(c['silent_server'] for c in s) for s in S),
            changes_held_by_each_difference=dict(C.Counter(c['held'] for c in allc)),
            Q3_combined_rule_first_single_change=wilson(sum(c['composite'] for c in ok1), len(ok1)), first_single_changes_unscored=len(single) - len(ok1),
            Q3_combined_rule_first_difference_of_any_kind=wilson(sum(c['composite'] for c in ok), len(ok)), first_differences_unscored=len(first) - len(ok),
            each_rule_first_single_change={k: sum(c['fired'][k] for c in single) for k in RULES},
            all_changes=dict(n=len(allc), combined=sum(c['composite'] is True for c in allc), unscored_tools=sum(c['unscored_tools'] for c in allc),
                             schema_opened_missed_by_S5=sum(c['schema_opened'] for c in allc), S3=sum(c['fired']['S3'] for c in allc)),
            Q4_differs_within_ten_minutes=wilson(sum(e['noisy'] for e in E if e['any']), sum(e['any'] for e in E)),
            servers_whose_titles_changed=sum(e['side']['titles_sha'] > 0 for e in E), servers_whose_instructions_changed=sum(e['side']['instructions_sha'] > 0 for e in E))
    R = out['groups']['random']; q = lambda k: (R[k]['k'], R[k]['n']); (c, m), (x, y) = map(q, ('Q3_combined_rule_first_single_change', 'Q4_differs_within_ten_minutes'))
    say = lambda have, v: 'no data' if not have else 'holds' if v() else 'wrong'
    out['verdicts_random_group'] = 'run is void' if out['run_is_void'] else dict(H3=say(m, lambda: 0.18 <= c / m <= 0.48),
                                                                                  H4=say(y, lambda: 10 * x >= y), H5=say(R['all_changes']['n'], lambda: R['all_changes']['S3'] == 0))
    return out, private


if __name__ == '__main__':
    a = argparse.ArgumentParser(); a.add_argument('root'); a.add_argument('--servers', required=True); a.add_argument('--frozen', required=True); a.add_argument('--lowdown', required=True); a.add_argument('--hits'); a = a.parse_args()
    res, private = score(frozen(a.frozen), a.root, json.loads(Path(a.servers).read_text()), obs=a.lowdown)
    print(json.dumps(res, indent=1))
    if a.hits: Path(a.hits).write_text(json.dumps(private, indent=1))
