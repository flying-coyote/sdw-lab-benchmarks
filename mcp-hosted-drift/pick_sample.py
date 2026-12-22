"""Picks the Part B server list from Lowdown's public daily files. Contacts no server.

Random group: fixed-sample servers that listed tools without a login on every one of the DAYS files, in the order of
sha256(SEED + name), taking one per web host, one per site and one per publisher until SIZE is reached.
Well-known group: one server per company in _work/well-known.json, which must have listed tools in the last three files.
The same files and seed give the same list. Run again at the freeze with the 14 files before it.

Usage: python3 -I pick_sample.py OBS_DIR LAST_DAY _work/servers.json [--days 14] [--size 100]
"""
import argparse, csv, datetime as dt, glob, gzip, hashlib, json, re, collections as C
from pathlib import Path
from urllib.parse import urlsplit
SEED = 'mcp-hosted-drift-2027/'
# Suffixes under which strangers each get their own name, so the label in front of the suffix is the site.
SHARED = ('workers.dev pages.dev vercel.app netlify.app onrender.com railway.app fly.dev supabase.co apify.actor web.app herokuapp.com '
          'run.app github.io azurewebsites.net azurecontainerapps.io amazonaws.com cloudfront.net expo.app replit.app lovable.app hf.space '
          'deno.dev deno.net ngrok.app ngrok.io ngrok-free.app neon.tech modal.run val.run koyeb.app chatgpt.site b4a.run glitch.me surge.sh').split()
TWO = re.compile(r'\.(co|com|org|net|gov|ac|edu|or|ne|go)\.[a-z]{2}$')
order = lambda n: hashlib.sha256((SEED + n).encode()).hexdigest()


def site(host):
    p = host.lower().split('.')
    for s in SHARED:
        if host.endswith('.' + s):
            k = len(s.split('.')) + 1
            return '.'.join(p[-(k if s != 'workers.dev' else 3):])
    return '.'.join(p[-3:] if TWO.search(host) else p[-2:])


def publisher(name):
    ns = name.split('/')[0].lower(); w = re.match(r'(dev\.workers\.[^.]+)\.', ns)
    return w[1] if w else ns


def load(obs, last, days):
    want = [(dt.date.fromisoformat(last) - dt.timedelta(days=i)).isoformat() for i in range(days)][::-1]
    have = {m[0]: f for f in glob.glob(obs + '/*.gz') if (m := re.search(r'\d{4}-\d\d-\d\d', f))}
    miss = [d for d in want if d not in have]
    if miss: raise SystemExit(f'missing daily files: {miss}')
    seen, latest = C.defaultdict(set), {}
    for d in want:
        for r in csv.DictReader(gzip.open(have[d], 'rt', newline='')):
            if r['reached_level'] != '2' or not r['target_id'].startswith('mcp:'): continue
            m = json.loads(r['metadata'] or '{}'); k = (r['target_id'][4:], m.get('remote_url') or '')
            if r['source'] == 'scanner': seen[k].add(d)
            latest[k] = dict(last=d, registry_version=m.get('registry_version'), tools=m.get('tool_count'))
    return want, seen, latest


def usable(u):
    p = urlsplit(u); return p.scheme == 'https' and p.hostname and not (p.query or p.fragment or p.username or p.password) and '{' not in u


def pick(want, seen, latest, known, size):
    out, hosts, sites, pubs, skipped = [], set(), set(), set(), C.Counter()
    def take(k, group, **kw):
        h = urlsplit(k[1]).hostname.lower(); hosts.add(h); sites.add(site(h)); pubs.add(publisher(k[0]))
        out.append(dict(id=k[0], url=k[1], group=group, registry_version=latest[k]['registry_version'], tools_when_picked=latest[k]['tools']) | kw)
    absent = []
    for co, hs in known['companies'].items():
        if co in known['dropped']: continue
        c = sorted((k for k in latest if usable(k[1]) and urlsplit(k[1]).hostname.lower() in hs and latest[k]['last'] in want[-3:]), key=lambda k: order(k[0] + k[1]))
        if c: take(c[0], 'well-known', company=co)
        else: absent.append(co)
    barred = {site(h) for hs in known['companies'].values() for h in hs}   # no company turns up in the random group too
    pool = sorted((k for k, d in seen.items() if len(d) == len(want)), key=lambda k: order(k[0] + k[1]))
    for k in pool:
        if sum(s['group'] == 'random' for s in out) == size: break
        if not usable(k[1]): skipped['address with a query or login in it'] += 1; continue
        h = urlsplit(k[1]).hostname.lower()
        why = 'well-known company' if site(h) in barred else 'same host or site' if h in hosts or site(h) in sites else 'same publisher' if publisher(k[0]) in pubs else None
        if why: skipped[why] += 1; continue
        take(k, 'random')
    return out, dict(eligible_for_random=len(pool), skipped=dict(skipped), companies_not_seen=absent)


if __name__ == '__main__':
    a = argparse.ArgumentParser(); a.add_argument('obs'); a.add_argument('last'); a.add_argument('out')
    a.add_argument('--days', type=int, default=14); a.add_argument('--size', type=int, default=100); a = a.parse_args()
    want, seen, latest = load(a.obs, a.last, a.days)
    known = json.loads((Path(__file__).parent / '_work' / 'well-known.json').read_text())
    out, note = pick(want, seen, latest, known, a.size)
    Path(a.out).write_text(json.dumps(out, indent=1) + '\n')
    g = C.Counter(s['group'] for s in out)
    print(json.dumps(note | dict(files=[want[0], want[-1]], picked=dict(g), total=len(out), sha256=hashlib.sha256(Path(a.out).read_bytes()).hexdigest()), indent=1))
