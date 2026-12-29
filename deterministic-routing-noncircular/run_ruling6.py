#!/usr/bin/env python3
"""RULING 6 STATISTICS RUN, 2026-12-28 (post-hoc, not pre-registered; new file, earlier files untouched).
Question: does ClickHouse column statistics (ALTER TABLE ... ADD/MATERIALIZE STATISTICS) remove the native-MergeTree
join cliff on the four cliff-shape queries (c.c_nationkey = s.s_nationkey), tpch_q5 and the 12 control joins?

Runs in drn-lab. Wraps the unchanged run_engines.py / load.py (imported, not edited). Changes:
  * WORK    -> _work_ruling6 (fresh Iceberg load: the drn volumes from November no longer exist)
  * RESULTS -> results/ruling6-2026-12-28 (oracle.json there is a byte copy of results/oracle.json)
  * loadavg() stamped with unix time, as in run_engines_quiet.py
  * query set limited to the 17 queries named above; output file per --tag
  * ClickHouse max_threads = 7 (host thread cap, see README of this run); same for every ClickHouse pass
Same protocol as 11-16: 1 discarded warmup + 5 timed trials, 300 s timeout, two strikes, oracle gate.

  python -B run_ruling6.py load | counts | run --arm A --tag T | add_stats | stats_report | sr_fresh --container N
"""
import json, re, sys, time
from pathlib import Path
sys.dont_write_bytecode = True
import run_engines as R
import pathlib
_mk = pathlib.Path.mkdir  # load.py mkdirs _work at import; inside drn-lab that path is a dangling symlink to E:
pathlib.Path.mkdir = lambda self, *a, **k: None if self.name == "_work" else _mk(self, *a, **k)
import load as L
pathlib.Path.mkdir = _mk
from ejs_queries import render, normalize, answers_equal

HERE = Path(__file__).parent
R.WORK = L.WORK = HERE / "_work_ruling6"
R.RESULTS = HERE / "results" / "ruling6-2026-12-28"
CLIFF = "c.c_nationkey = s.s_nationkey"
MAX_THREADS = 7
_orig_loadavg = R.loadavg
R.loadavg = lambda: (_orig_loadavg() or [None] * 3) + [round(time.time(), 3)]

_orig_ch_init = R.ClickHouse.__init__


def _ch_init(self):
    _orig_ch_init(self)
    self.client.set_client_setting("max_threads", MAX_THREADS)


R.ClickHouse.__init__ = _ch_init

corpus = json.loads((HERE / "queries" / "corpus.json").read_text())["queries"]
JOINS = [q["id"] for q in corpus if q["family"] in ("join_3to4", "join_5to6")]
CLIFF_IDS = [q["id"] for q in corpus if q["id"] in JOINS and CLIFF in q["sql"]]
CONTROL_IDS = [i for i in JOINS if i not in CLIFF_IDS]
KEEP = {f"corpus:{i}" for i in JOINS} | {"anchor:tpch_q5"}
_orig_qs = R.query_set
R.query_set = lambda which: [x for x in _orig_qs("all") if f"{x[0]}:{x[1]}" in KEEP]


def run(arm, tag, resume):
    """run_engines.run writes raw_<arm>.json; keep that, then copy to raw_<tag>.json."""
    R.run(arm, "all", 5, resume)
    src = R.RESULTS / f"raw_{arm}.json"
    if tag != arm:  # 2026-12-29 fix: with tag == arm the copy hit itself and unlink deleted the only file
        (R.RESULTS / f"raw_{tag}.json").write_text(src.read_text())
        src.unlink()


def counts():
    import pyarrow.parquet as pq
    locs = json.loads((R.WORK / "table_locations.json").read_text())
    c = R.make_client("clickhouse_iceberg")
    out, ok = {}, True
    for arm in ("clickhouse_iceberg", "clickhouse_native"):
        refs = R.table_refs(arm)
        for ident, meta in locs.items():
            ns, name = ident.split(".")
            n = c.run(f"SELECT count() FROM {refs[name]}")[0][0]
            pr = pq.ParquetFile(L.TABLES[ns][name]).metadata.num_rows
            out[f"{arm}:{ident}"] = {"count": n, "parquet_rows": pr, "match": n == pr == meta["rows"]}
            ok &= n == pr == meta["rows"]
            print(arm, ident, n, pr, flush=True)
    (R.RESULTS / "data_gate_counts.json").write_text(json.dumps({"all_match": ok, "counts": out}, indent=1))
    print("GATE1", "PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)


def ch():
    import clickhouse_connect
    return clickhouse_connect.get_client(host="clickhouse", port=8123, password=R.CH_PASSWORD,
                                         send_receive_timeout=7200)


def add_stats():
    """Declare statistics on every column of every bench table, then MATERIALIZE them synchronously.
    Types: tdigest + minmax + uniq on numeric columns, uniq + countmin on the rest."""
    c = ch()
    tables = [r[0] for r in c.query("SELECT name FROM system.tables WHERE database='bench'").result_rows]
    log = {"tables": {}}
    for t in tables:
        cols = c.query(f"SELECT name, type FROM system.columns WHERE database='bench' AND table='{t}'").result_rows
        decl = []
        for name, typ in cols:
            base = re.sub(r"^(Nullable|LowCardinality)\((.*)\)$", r"\2", typ)
            numeric = bool(re.match(r"^(U?Int\d+|Float\d+|Decimal|Date)", base))
            kinds = "tdigest, minmax, uniq" if numeric else "uniq, countmin"
            decl.append((name, typ, kinds))
        t0 = time.time()
        for name, typ, kinds in decl:
            c.command(f"ALTER TABLE bench.{t} ADD STATISTICS IF NOT EXISTS `{name}` TYPE {kinds}",
                      settings={"allow_experimental_statistics": 1})
        c.command(f"ALTER TABLE bench.{t} MATERIALIZE STATISTICS ALL",
                  settings={"mutations_sync": 2, "allow_experimental_statistics": 1})
        log["tables"][t] = {"columns": [[n, ty, k] for n, ty, k in decl], "seconds": round(time.time() - t0, 1)}
        print(t, len(decl), "columns", log["tables"][t]["seconds"], "s", flush=True)
    stats_report(c, log)


def stats_report(c=None, log=None):
    c = c or ch()
    log = log or {}
    log["mutations"] = [list(r) for r in c.query(
        "SELECT table, command, is_done, latest_fail_reason FROM system.mutations WHERE database='bench'").result_rows]
    log["parts_with_stats"] = [list(r) for r in c.query(
        "SELECT table, count(), sum(length(statistics)) FROM system.parts_columns "
        "WHERE database='bench' AND active GROUP BY table ORDER BY table").result_rows] if False else None
    log["settings"] = [list(r) for r in c.query(
        "SELECT name, value, changed FROM system.settings WHERE name ILIKE '%statistic%' OR name ILIKE '%join_order%' "
        "OR name = 'query_plan_join_swap_table'").result_rows]
    log["version"] = c.query("SELECT version()").result_rows[0][0]
    (R.RESULTS / "statistics_materialize.json").write_text(json.dumps(log, indent=1, default=str))
    print(json.dumps({k: v for k, v in log.items() if k != "tables"}, indent=1, default=str))


def sr_fresh(container):
    """5 executions of join_3to4_04 on one freshly created StarRocks container; fresh client each, no retries."""
    oracle = json.loads((R.RESULTS / "oracle.json").read_text())["answers"]
    sql = {q["id"]: q["sql"] for q in corpus}["join_3to4_04"]
    refs = R.table_refs("starrocks")
    out = {"mode": "sr_fresh_probe_ruling6", "container": container, "id": "join_3to4_04", "runs": []}
    for i in range(5):
        c = R.make_client("starrocks"); la = R.loadavg(); t0 = time.perf_counter()
        try:
            rows = c.run(render(sql, refs))
            rec = {"i": i, "s": round(time.perf_counter() - t0, 3), "load": la,
                   "matches_oracle": answers_equal(normalize(rows), oracle["join_3to4_04"])}
        except Exception as e:
            rec = {"i": i, "s": round(time.perf_counter() - t0, 3), "load": la, "err": str(e)[:300]}
        out["runs"].append(rec); print(rec, flush=True)
    out["version"] = R.make_client("starrocks").version()
    (R.RESULTS / f"sr_fresh_{container}.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    R.WORK.mkdir(exist_ok=True); R.RESULTS.mkdir(parents=True, exist_ok=True)
    mode = sys.argv[1]
    if mode == "load":
        L.load_iceberg(); L.pin_metadata()
    elif mode == "load_native":
        L.load_ch_native()
    elif mode == "counts":
        counts()
    elif mode == "run":
        a = dict(zip(sys.argv[2::2], sys.argv[3::2]))
        run(a["--arm"], a["--tag"], a.get("--resume") == "1")
    elif mode == "add_stats":
        add_stats()
    elif mode == "stats_report":
        stats_report()
    elif mode == "sr_fresh":
        sr_fresh(sys.argv[3])
