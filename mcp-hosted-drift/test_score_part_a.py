"""Made-up servers with known answers. Run: python3 test_score_part_a.py"""
import csv, gzip, json, os, sys, tempfile, hashlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import score_part_a as A
h = lambda x: hashlib.sha256(str(x).encode()).hexdigest()
# server -> list of (day, description, server version, registry version); day 6 is after the window (last = 5)
D = {'p/quiet': [(d, 0, '1', '1') for d in range(1, 7)],
     'p/silent': [(1, 0, '1', '1'), (2, 1, '1', '1'), (3, 1, '1', '1')],                       # silent both ways
     'q/bumped': [(1, 0, '1', '1'), (2, 1, '2', '2'), (3, 1, '2', '2')],                       # silent neither way
     'q/serveronly': [(1, 0, '1', '1'), (2, 1, '2', '1'), (3, 1, '2', '1')],                   # silent by registry only
     'q/laterbump': [(1, 0, '1', '1'), (2, 1, '1', '1'), (3, 1, '1', '2')],                    # registry bump a day late
     'q/noversion': [(1, 0, None, '1'), (2, 1, None, '1'), (3, 1, None, '1')],                 # missing is not silent
     'r/flaps': [(d, d % 2, '1', '1') for d in range(1, 7)],                                   # never settles
     'r/gap': [(1, 0, '1', '1'), (4, 1, '1', '1'), (5, 1, '1', '1')],                          # change across a gap
     'r/edge': [(4, 0, '1', '1'), (5, 1, '1', '1'), (6, 1, '1', '1')],                         # confirmed by the extra day
     'r/outside': [(4, 0, '1', '1'), (5, 0, '1', '1'), (6, 1, '1', '1')],                      # change after the window
     'r/once': [(1, 0, '1', '1')]}                                                             # not eligible
with tempfile.TemporaryDirectory() as t:
    for d in range(1, 7):
        with gzip.open(f'{t}/2027-01-0{d}.csv.gz', 'wt', newline='') as f:
            w = csv.writer(f); w.writerow('target_id observed_at source reached_level metadata'.split())
            for s, L in D.items():
                for x, desc, v, r in L:
                    if x == d: w.writerow([s, f'2027-01-0{d}T01:00:00', 'scanner', 2, json.dumps(dict(remote_url='u', schema_hash=h('s'), desc_hash=h(desc), names_hash=h('n'), server_version=v, registry_version=r))])
            w.writerow(['z/other', f'2027-01-0{d}T01:00:00', 'scanner_rotating', 2, json.dumps(dict(remote_url='u', schema_hash=h('s'), desc_hash=h(d)))])
    R = A.score(A.load(t, '2027-01-01', '2027-01-05'), '2027-01-05')
print(json.dumps(R))
exp = dict(eligible=10, settled=6, not_settled=4, gap=1, silent_server=3, silent_registry=4, silent_both=2, no_server_version=1)
got = {'eligible': R['eligible'], **{k: R['changes'][k] for k in exp if k != 'eligible'}}
assert got == exp, (got, exp)
assert R['changed_servers'][:2] == [6, 10] and R['Q1_silent_by_server_version'][:2] == [3, 6] and R['Q2_silent_by_registry_version'][:2] == [4, 6]
assert R['H1'] == 'wrong' and R['H2'] == 'holds'
print('ok')
