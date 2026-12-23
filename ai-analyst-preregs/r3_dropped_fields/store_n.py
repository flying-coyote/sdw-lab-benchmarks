"""Store N for the R3 testbed volume levels, and a read-only view layer that shows it to the analyst agent.

Store N is bench-a's documented coarse store (`bench-a-context-collapse/stores.py: build_store_n`, defaults
unchanged: 5-minute network rollup, 64-character command lines, DNS queries seen fewer than 3 times dropped,
MFA absence coerced to false, one ingestion time, no session or asset table). This module builds it from the
same raw corpus `make_volume.py` wrote for each R3 level, so Store F and Store N at a level share every row
before normalization. Nothing in bench-a, the testbed generator or the frozen R3 harness is edited: module
globals are redirected exactly as `make_volume.py` does.

The view layer keeps R3's table names and column names wherever Store N still has the data, and leaves out
every column Store N does not carry. A dropped column is absent, not NULL, so the schema the agent reads is the
schema a real coarse pipeline would hand it.

    python3 store_n.py 1            # builds r3_freeze_candidate/_work/vol1x/store_n/events.parquet
"""
import os
import sys

import duckdb

HERE = os.path.dirname(os.path.abspath(__file__))
LAB = os.path.abspath(os.path.join(HERE, "..", ".."))
FC = os.path.join(HERE, "..", "r3_freeze_candidate")
VOL_ROOT = os.environ.get("R3_VOLUME_ROOT", os.path.join(FC, "_work"))

# R3 table -> (Store N class_uid, [(view column, Store N expression)]). Columns not listed here are dropped in
# Store N and therefore absent from the view. Mapping follows stores.py build_store_n branch by branch.
VIEWS = {
    "process": (1007, [("time", "time"), ("device_hostname", "device_host"), ("actor_user_uid", "user_uid"),
                       ("image_name", "image_name"), ("cmd_line", "cmd_line")]),
    "auth": (3002, [("time", "time"), ("user_uid", "user_uid"), ("src_country", "src_country"),
                    ("src_ip", "src_ip"), ("outcome", "outcome")]),
    "network": (4001, [("time", "time"), ("src_ip", "src_ip"), ("dst_ip", "dst_ip"), ("dst_port", "dst_port"),
                       ("bytes_out", "bytes_out"), ("bytes_in", "bytes_in"), ("flow_count", "flow_count")]),
    "dns": (4003, [("time", "time"), ("src_ip", "src_ip"), ("query_hostname", "query_hostname")]),
    "api": (6003, [("time", "time"), ("service", "service"), ("api_operation", "api_operation"),
                   ("actor_user_uid", "user_uid"), ("src_ip", "src_ip"), ("mfa_value", "is_mfa")]),
}
# What the agent is told about each column that changed meaning (kept short: a real schema doc would say this).
NOTES = {
    "network": "rows are 5-minute flow rollups per (src_ip, dst_ip, dst_port); flow_count = connections rolled up",
    "process": "cmd_line is truncated to 64 characters",
    "dns": "queries seen fewer than 3 times in the store are not kept",
}


def store_n_dir(level):
    return os.path.join(VOL_ROOT, f"vol{level}x", "store_n")


def build(level):
    """Build Store N for one R3 level from that level's raw corpus (written by make_volume.py)."""
    sys.path.insert(0, os.path.join(LAB, "bench-a-context-collapse"))
    sys.path.insert(0, os.path.join(LAB, "lib"))
    import stores as S  # noqa: E402  bench-a, unmodified
    d = os.path.join(VOL_ROOT, f"vol{level}x")
    if not os.path.isdir(os.path.join(d, "raw")):
        raise SystemExit(f"{d}/raw missing: run r3_freeze_candidate/make_volume.py {level} first")
    S.RAW, S.WORK, S.GT = os.path.join(d, "raw"), d, os.path.join(d, "ground_truth.json")
    con = duckdb.connect(":memory:")
    con.execute("SET threads=7")
    S._views(con)
    out = S.build_store_n(con)
    n = con.execute(f"SELECT count(*) FROM read_parquet('{out}/events.parquet')").fetchone()[0]
    con.close()
    print(f"vol{level}x store_n: {n} rows -> {out}", flush=True)
    return out


def view_columns():
    return {t: [c for c, _ in cols] for t, (_, cols) in VIEWS.items()}


def connect(level=1, notes=True):
    """(con, tables) in the shape harness.episode() takes: tables maps name -> column list text for the prompt."""
    ev = os.path.join(store_n_dir(level), "events.parquet")
    if not os.path.exists(ev):
        raise SystemExit(f"{ev} missing: run store_n.py {level}")
    con = duckdb.connect(":memory:")
    con.execute("SET threads=7")
    con.execute(f"CREATE TABLE _n AS SELECT * FROM read_parquet('{ev}')")
    tables = {}
    for t, (cls, cols) in VIEWS.items():
        sel = ", ".join(f"{expr} AS {name}" for name, expr in cols)
        con.execute(f"CREATE TABLE {t} AS SELECT {sel} FROM _n WHERE class_uid = {cls}")
        desc = ", ".join(c for c, _ in cols)
        tables[t] = desc + (f"  -- {NOTES[t]}" if notes and t in NOTES else "")
    con.execute("DROP TABLE _n")
    con.execute("SET enable_external_access=false")
    return con, tables


if __name__ == "__main__":
    for a in sys.argv[1:] or ["1"]:
        build(int(a))
