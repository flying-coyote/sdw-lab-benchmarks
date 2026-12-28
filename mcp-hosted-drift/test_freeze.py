"""Checks the server picker and the freeze on made-up daily files in a temporary folder. Contacts nothing.
Run: python3 test_freeze.py"""
import csv, datetime as dt, gzip, json, os, shutil, subprocess, sys, tempfile
from pathlib import Path
sys.dont_write_bytecode = True; HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
import capture as K, freeze as F, pick_sample as P
n = 0
def check(what, ok):
    global n
    if not ok: print('FAIL', what); sys.exit(1)
    n += 1; print('ok  ', what)
def stops(f, *a, **k):
    try: f(*a, **k); return False
    except SystemExit: return True
T = tempfile.TemporaryDirectory(); root = Path(T.name); obs = root / 'obs'; obs.mkdir()
days = [(dt.date(2026, 12, 25) + dt.timedelta(days=i)).isoformat() for i in range(14)]
plain = [f'org{i}.example/s' for i in range(12)]
for i, d in enumerate(days):
    rows = [(x, f'https://{x.split("/")[0]}/mcp', 'scanner', '2') for x in plain]
    rows += [('org0.example/twin', 'https://org0.example/two', 'scanner', '2'), ('big.example/a', 'https://mcp.big.example/mcp', 'scanner_rotating', '2'),
             ('fails.example/s', 'https://fails.example/mcp', 'scanner', '0' if i == 5 else '2'), ('out.example/s', 'https://out.example/mcp', 'scanner', '2')]
    if i not in (3, 4): rows.append(('skipped2.example/s', 'https://skipped2.example/mcp', 'scanner', '2'))       # Lowdown didn't try it twice
    if i not in (3, 4, 5): rows.append(('skipped3.example/s', 'https://skipped3.example/mcp', 'scanner', '2'))
    with gzip.open(obs / f'{d}.csv.gz', 'wt', newline='') as f:
        w = csv.writer(f); w.writerow(['target_id', 'observed_at', 'reached_level', 'source', 'metadata'])
        for x, u, s, l in rows: w.writerow(['mcp:' + x, d + 'T01:00:00', l, s, json.dumps(dict(remote_url=u, registry_version='1', tool_count=3))])
known = dict(companies={'Big': ['mcp.big.example'], 'No': ['no.example']}, dropped={'No': 'terms'})
want, steady, latest = P.load(str(obs), days[-1], 14); out, note = P.pick(want, steady, latest, known, 99, ['OUT.example']); ids = {s['id'] for s in out}
check('one failed read leaves a server out', 'fails.example/s' not in ids)
check('two days Lowdown skipped are allowed, three are not', 'skipped2.example/s' in ids and 'skipped3.example/s' not in ids)
check('opted-out owners are left out', 'out.example/s' not in ids and note['skipped']['owner opted out'] == 1)
check('one server per site, and the company server is in its own group', len(ids & {'org0.example/s', 'org0.example/twin'}) == 1 and [s['id'] for s in out if s['group'] == 'well-known'] == ['big.example/a'])
check('the same files give the same list', P.pick(want, steady, latest, known, 99, ['OUT.example'])[0] == out)

def copy(name):
    d = root / name / 'mcp-hosted-drift'; d.mkdir(parents=True); fr = root / name / 'mcp-manifest-drift-20/scripts/frozen'; fr.mkdir(parents=True)
    for f in F.FILES[:-1]:
        shutil.copy(HERE / f, d)
    shutil.copy(HERE / F.FILES[-1], fr); (d / '_work').mkdir(); (d / '_work/well-known.json').write_text(json.dumps(known)); return d
if (HERE / 'PREREGISTRATION.sha256').exists(): print(f'{n} checks passed; the plan is already frozen, so the freeze itself is not rehearsed'); sys.exit()
now = dt.datetime(2027, 1, 8, 15, tzinfo=dt.timezone.utc); go = lambda d, **k: F.freeze(str(obs), days[-1], 'Reviewed by the owner on January 8, 2027.', here=d, **(dict(size=10, now=now) | k))
d = copy('a'); r = go(d); text = (d / 'PREREGISTRATION.md').read_text(); cfg = json.loads((d / 'settings.json').read_text()); servers = json.loads((d / '_work/servers.json').read_text())
check('no blanks are left, and the stamp is there', '{{' not in text and 'frozen-at: 2027-01-08T15:00:00Z' in text and 'DRAFT' not in text and 'December 25, 2026 to January 7, 2027' in text and '11: 10 random and 1 well-known.' in text)
check('no server name is in the public files', not any(s['id'] in x or s['url'] in x for s in servers for x in (text, json.dumps(cfg))))
check('sha256sum verifies the freeze', subprocess.run(['sha256sum', '-c', '--quiet', 'PREREGISTRATION.sha256'], cwd=d).returncode == 0)
S = lambda: K.settings(d / 'settings.json', d / '_work/servers.json'); D = dt.date(2027, 1, 11)
check('a frozen plan still needs the owner to approve live runs', K.problems(S(), servers, D) == ['owner decision missing: live_approved_by_owner'])
L = d / '_work/local.json'; L.write_text(json.dumps(dict(live_approved_by_owner=True, opted_out=['x.example'])))
check('approval and opt-outs come from the private file and leave the hashes alone', K.problems(S(), servers, D) == [] and S()['opted_out'] == ['x.example'] and subprocess.run(['sha256sum', '-c', '--quiet', 'PREREGISTRATION.sha256'], cwd=d).returncode == 0)
L.write_text(json.dumps(dict(live_approved_by_owner='yes'))); check('only a plain true approves', K.problems(S(), servers, D) == ['owner decision missing: live_approved_by_owner'])
L.write_text(json.dumps(dict(max_pages=9))); check('the private file cannot change other settings', stops(S))
L.unlink(); check('a changed server list is refused', K.problems(S(), servers[:-1], D) != ['owner decision missing: live_approved_by_owner'])
check('a second freeze is refused', stops(go, d))
check('a freeze on or after the first read is refused', stops(go, copy('b'), now=now + dt.timedelta(days=3)))
e = copy('c'); (e / '_work/data').mkdir(); check('a freeze after a capture is refused', stops(go, e))
e = copy('d'); before = (e / 'settings.json').read_text(); check('too few servers stops the freeze and changes nothing', stops(go, e, size=50) and (e / 'settings.json').read_text() == before and not (e / 'PREREGISTRATION.sha256').exists() and 'DRAFT' in (e / 'PREREGISTRATION.md').read_text())
T.cleanup(); print(f'\n{n} checks passed')
