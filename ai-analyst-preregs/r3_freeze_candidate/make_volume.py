"""Generate testbed Store F at 1x / 4x / 16x background, same seed and same planted chain.

Scaling rule (documented in volume_levels.json): users, sessions, conn, dns, process and cloud counts
are multiplied by the factor; days, n_hosts and auth_per_user_day are held fixed, so the chain day
(days // 2), the chain timing and every planted row are byte-identical across levels, and only the
benign background grows. Uses the testbed generator and bench-a stores.py unmodified (module globals
WORK/RAW/GT are redirected, nothing is edited in those repos).

    python3 make_volume.py 1 4 16
"""
import hashlib
import json
import os
import sys

import duckdb

HERE = os.path.dirname(os.path.abspath(__file__))
LAB = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(LAB, "ocsf-semantic-testbed"))
sys.path.insert(0, os.path.join(LAB, "bench-a-context-collapse"))
sys.path.insert(0, os.path.join(LAB, "lib"))
import generate as G  # noqa: E402
import stores as S  # noqa: E402
from common import canonical, logical_fingerprint  # noqa: E402

OUT = os.environ.get("R3_VOLUME_ROOT", os.path.join(HERE, "_work"))
SCALE_KEYS = ["users", "sessions", "conn", "dns", "process", "cloud"]


def level(factor):
    cfg = dict(G.SCALES["full"])
    for k in SCALE_KEYS:
        cfg[k] = cfg[k] * factor
    d = os.path.join(OUT, f"vol{factor}x")
    os.makedirs(d, exist_ok=True)
    G.apply_chain("A")
    streams, gt = G.build(cfg)
    fp = G.fingerprint(streams, gt)
    chain_h = hashlib.sha256()
    for src in sorted(streams):
        rows = sorted((canonical(r) for r in streams[src] if r.get("_needle_id")))
        chain_h.update(f"{src}:{len(rows)}".encode())
        for r in rows:
            chain_h.update(r.encode())
    chain_fp = chain_h.hexdigest()
    G.WORK = d
    manifest = G.write(streams, gt, f"full_x{factor}")
    del streams
    S.RAW, S.WORK, S.GT = os.path.join(d, "raw"), d, os.path.join(d, "ground_truth.json")
    con = duckdb.connect(":memory:")
    con.execute("SET threads=7")
    S._views(con)
    f_dir = S.build_store_f(con)
    tabs = {}
    for t in ["process", "auth", "network", "dns", "api", "session", "asset"]:
        p = os.path.join(f_dir, t + ".parquet")
        n = con.execute(f"select count(*) from read_parquet('{p}')").fetchone()[0]
        tabs[t] = {"rows": n, "logical_fingerprint_md5": logical_fingerprint(con, f"SELECT * FROM read_parquet('{p}')")}
    con.close()
    rec = {"factor": factor, "cfg": cfg, "dir": d, "generator_fingerprint_sha256": fp,
           "manifest_fingerprint_sha256": manifest["fingerprint_sha256"], "chain_rows_fingerprint_sha256": chain_fp,
           "raw_counts": manifest["counts"], "store_f": tabs}
    json.dump(rec, open(os.path.join(d, "level.json"), "w"), indent=1)
    print(factor, "ok", fp[:16], chain_fp[:16], flush=True)
    return rec


if __name__ == "__main__":
    for f in sys.argv[1:]:
        level(int(f))
