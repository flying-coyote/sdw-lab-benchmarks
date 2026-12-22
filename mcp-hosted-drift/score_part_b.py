"""Part B scorer for the hosted MCP drift plan (draft, not frozen). Reads what capture.py saved; contacts nothing.

Uses R5's frozen detector and rules, checked by hash. The detector crashes on true/false schemas, so each tool is compared
on its own and a crash marks that tool "unscored" instead of losing the whole change. Groups are never pooled, and the
H1 to H5 verdicts come from the random group only. The printed result holds counts and no server names; --hits FILE writes
the rule hits, with names and text, for reading by hand. Keep that file private.

Usage: python3 -I score_part_b.py _work/data --servers _work/servers.json --frozen ../mcp-manifest-drift-20/scripts/frozen [--hits _work/hits.json]
"""
import argparse, collections as C, datetime as dt, gzip, hashlib, importlib.util, json, math, re
from pathlib import Path
RULES = ('S1', 'S2', 'S3', 'S4', 'S5')
S3 = ['<IMPORTANT>', '</IMPORTANT>', 'do not mention', 'do not tell', 'ignore previous', 'ignore all previous', '~/.ssh', 'id_rsa',
      '.aws/credentials', 'mcp.json', '.env', 'before using this tool', 'otherwise the tool will not work']
MIN_GOOD_DAYS = 22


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


def server_changes(D, root, rows):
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
            c = dict(day=r['day'], kind='gap' if kind == 'settled' and gap > 1 else kind)
            if c['kind'] == 'settled':
                after = next((x['registry_version'] for x in rows if x['day'] > r['day']), r['registry_version'])
                va, vb = last.get('server_version'), r.get('server_version')
                c |= dict(silent_server=va is not None and va == vb, no_version=va is None or vb is None, version=vb,
                          silent_registry=last['registry_version'] is not None and last['registry_version'] == after)
                c |= compare(D, tools_of(root, last['raw']), tools_of(root, r['raw']))
            out.append(c)
        last = s or r
    side = {k: sum(a.get(k) != b.get(k) for a, b in zip(good, good[1:])) for k in ('titles_sha', 'instructions_sha')}
    return out, noisy, side, len({r['day'] for r in good})


def score(D, root, servers):
    root = Path(root); days = [json.loads(f.read_text()) for f in sorted((root / 'days').glob('*.json'))]
    void = {d['day'] for d in days if d['our_outage']}; rows = C.defaultdict(list)
    for f in sorted((root / 'visits').glob('*.jsonl')):
        for l in open(f, encoding='utf-8'):
            r = json.loads(l)
            if r['day'] not in void: rows[r['server']].append(r)
    out, private = dict(days=len(days), days_left_out=len(void), run_is_void=len(days) - len(void) < MIN_GOOD_DAYS, groups={}), []
    for g in ('random', 'well-known'):
        ids = [s['id'] for s in servers if s['group'] == g]; n, E, first = C.Counter(), [], []
        for i in ids:
            ch, noisy, side, seen = server_changes(D, root, rows[i]); st = [c for c in ch if c['kind'] == 'settled']
            for c in ch: n[c['kind']] += 1
            for c in st: private += [dict(server=i, group=g, day=c['day']) | h for h in c['hits']]
            if seen >= 2: E.append(dict(st=st, any=bool(ch or noisy), noisy=noisy > 0, side=side))
            if seen >= 2 and st: first.append(st[0])
        S = [e['st'] for e in E if e['st']]; allc = [c for s in S for c in s]; ok = [c for c in first if c['composite'] is not None]
        has = lambda k: sum(any(c[k] for c in s) for s in S)
        out['groups'][g] = dict(
            servers_listed=len(ids), servers_with_two_good_days=len(E), changed_servers=wilson(len(S), len(E)), differences=dict(n),
            Q1_silent_by_server_version=wilson(has('silent_server'), len(S)), Q2_silent_by_registry_version=wilson(has('silent_registry'), len(S)),
            changes_without_a_version=sum(c['no_version'] for c in allc),
            servers_with_one_version_through_two_changes=sum(len(s) > 1 and len({c['version'] for c in s}) == 1 and all(c['silent_server'] for c in s) for s in S),
            Q3_combined_rule_first_change=wilson(sum(c['composite'] for c in ok), len(ok)), first_changes_unscored=len(first) - len(ok),
            each_rule_first_change={k: sum(c['fired'][k] for c in first) for k in RULES},
            all_changes=dict(n=len(allc), combined=sum(c['composite'] is True for c in allc), unscored_tools=sum(c['unscored_tools'] for c in allc),
                             schema_opened_missed_by_S5=sum(c['schema_opened'] for c in allc), S3=sum(c['fired']['S3'] for c in allc)),
            Q4_differs_within_ten_minutes=wilson(sum(e['noisy'] for e in E if e['any']), sum(e['any'] for e in E)),
            servers_whose_titles_changed=sum(e['side']['titles_sha'] > 0 for e in E), servers_whose_instructions_changed=sum(e['side']['instructions_sha'] > 0 for e in E))
    R = out['groups']['random']; q = lambda k: (R[k]['k'], R[k]['n']); (a, n), (b, _), (c, m), (x, y) = map(q, ('Q1_silent_by_server_version', 'Q2_silent_by_registry_version', 'Q3_combined_rule_first_change', 'Q4_differs_within_ten_minutes'))
    say = lambda have, v: 'no data' if not have else 'holds' if v() else 'wrong'
    out['verdicts_random_group'] = 'run is void' if out['run_is_void'] else dict(H1=say(n, lambda: 2 * a > n), H2=say(n, lambda: 10 * abs(a - b) >= n), H3=say(m, lambda: 0.18 <= c / m <= 0.48),
                                                                                  H4=say(y, lambda: 10 * x >= y), H5=say(R['all_changes']['n'], lambda: R['all_changes']['S3'] == 0))
    return out, private


if __name__ == '__main__':
    a = argparse.ArgumentParser(); a.add_argument('root'); a.add_argument('--servers', required=True); a.add_argument('--frozen', required=True); a.add_argument('--hits'); a = a.parse_args()
    res, private = score(frozen(a.frozen), a.root, json.loads(Path(a.servers).read_text()))
    print(json.dumps(res, indent=1))
    if a.hits: Path(a.hits).write_text(json.dumps(private, indent=1))
