"""Freezes the plan, once: picks the server list, stamps PREREGISTRATION.md and writes PREREGISTRATION.sha256. Contacts no server.

It fills in the draft's four blanks, puts the list's hash in settings.json, and refuses if a freeze file already exists.
The server list stays in _work. Check a freeze with: cd mcp-hosted-drift && sha256sum -c PREREGISTRATION.sha256

Usage: python3 -I freeze.py OBS_DIR LAST_DAY --review "Reviewed by the owner on DATE." [--size 200]
"""
import argparse, collections as C, datetime as dt, hashlib, json, re, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
import capture as K, pick_sample as P
FILES = ('PREREGISTRATION.md', 'settings.json', 'capture.py', 'pick_sample.py', 'cadence_check.py', 'score_part_a.py', 'score_part_b.py',
         '../mcp-manifest-drift-20/scripts/frozen/SHA256SUMS')


def freeze(obs, last, review, size=200, here=HERE, now=None):
    now = now or dt.datetime.now(dt.timezone.utc); W = here / '_work'; doc = here / 'PREREGISTRATION.md'; out = here / 'PREREGISTRATION.sha256'
    if out.exists(): raise SystemExit('already frozen: PREREGISTRATION.sha256 exists')
    text, cfg_text = doc.read_text(), (here / 'settings.json').read_text(); cfg = json.loads(cfg_text)
    if now.date() >= dt.date.fromisoformat(cfg['first_day']): raise SystemExit('too late: the first read is due, and a plan is never frozen after its run starts')
    if (W / 'data').exists(): raise SystemExit('_work/data exists: a capture may already have run')
    if cfg['servers_sha256'] is not None: raise SystemExit('settings.json already holds a server list hash')
    local = json.loads((W / 'local.json').read_text()) if (W / 'local.json').exists() else {}
    if local.get('live_approved_by_owner'): raise SystemExit('live runs are already approved: freeze first')
    want, steady, latest = P.load(obs, last, 14); known = json.loads((W / 'well-known.json').read_text())
    servers, note = P.pick(want, steady, latest, known, size, local.get('opted_out', ())); g = C.Counter(s['group'] for s in servers)
    if g['random'] != size: raise SystemExit(f"only {g['random']} random servers found")
    h = K.sha(K.canon(servers)); long = lambda d: f'{dt.date.fromisoformat(d):%B} {int(d[-2:])}, {d[:4]}'
    fill = {'REVIEW': review, 'SERVERS': h, 'FILES': f'{long(want[0])} to {long(want[-1])}', 'GROUPS': f"{len(servers)}: {g['random']} random and {g['well-known']} well-known."}
    for k, v in fill.items():
        if text.count('{{' + k + '}}') != 1: raise SystemExit(f'blank {k} is missing from the draft')
        text = text.replace('{{' + k + '}}', v)
    for a, b in (('status: DRAFT, not frozen', 'status: frozen before the first read'), ('frozen-at: not yet', f'frozen-at: {now:%Y-%m-%dT%H:%M:%SZ}')):
        if text.count(a) != 1: raise SystemExit(f'the draft has no line "{a}"')
        text = text.replace(a, b)
    if '{{' in text or cfg_text.count('"servers_sha256": null') != 1: raise SystemExit('a blank was left over')
    if any(s['id'] in text or s['url'] in text for s in servers): raise SystemExit('a server name got into the public text')
    (W / 'servers.json').write_text(json.dumps(servers, indent=1) + '\n'); doc.write_text(text)
    (here / 'settings.json').write_text(cfg_text.replace('"servers_sha256": null', f'"servers_sha256": "{h}"'))
    out.write_text(''.join(f'{hashlib.sha256((here / f).read_bytes()).hexdigest()}  {f}\n' for f in FILES))
    return dict(frozen_at=f'{now:%Y-%m-%dT%H:%M:%SZ}', servers=dict(g), servers_sha256=h, files=[want[0], want[-1]], picker=note)


if __name__ == '__main__':
    a = argparse.ArgumentParser(); a.add_argument('obs'); a.add_argument('last'); a.add_argument('--review', required=True); a.add_argument('--size', type=int, default=200); a = a.parse_args()
    print(json.dumps(freeze(a.obs, a.last, a.review, a.size), indent=1))
