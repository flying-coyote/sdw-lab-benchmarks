"""Freeze-candidate hash table. Writes hashes.json. Read-only on everything it hashes; threads capped at 7."""
import hashlib, json, os, sys
import duckdb
HERE = os.path.dirname(os.path.abspath(__file__))
PRE = os.path.abspath(os.path.join(HERE, ".."))
LAB = os.path.abspath(os.path.join(PRE, ".."))
sys.path.insert(0, os.path.join(PRE, "r3_harness")); sys.path.insert(0, os.path.join(LAB, "lib"))
import harness as H  # noqa: E402
from common import logical_fingerprint  # noqa: E402

def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()

rel = lambda p: os.path.relpath(p, PRE)
out = {"files": {}}
for p in [os.path.join(HERE, "hunts.json"), os.path.join(HERE, "gold.json")] + \
         [os.path.join(H.PROMPTS, f) for f in sorted(os.listdir(H.PROMPTS))] + \
         [os.path.join(PRE, "r3_harness", "harness.py"), os.path.join(PRE, "r3_harness", "run_r3.py"), os.path.join(HERE, "run_manifest.json")]:
    out["files"][rel(p)] = sha(p)
out["deny_settings"] = {"content": json.dumps({"permissions": {"deny": H.AGY_DENY}}),
                        "sha256": hashlib.sha256(json.dumps({"permissions": {"deny": H.AGY_DENY}}).encode()).hexdigest()}
import sys; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "r3_harness")); import harness as H
bp = os.path.realpath(H.AGY_BIN)
out["agy_binary"] = {"path": bp, "sha256": sha(bp)}
# APT29 store: sorted parquet files, resolved symlinks; plus logical fingerprint of the tables as loaded (clock fix applied)
ap = os.path.realpath(H.APT_STORE)
fs = sorted(f for f in os.listdir(ap) if f.endswith(".parquet"))
per = {f: sha(os.path.join(ap, f)) for f in fs}
agg = hashlib.sha256("".join(f"{f}:{per[f]}\n" for f in fs).encode()).hexdigest()
con, tables = H.connect("apt29-real")
loaded = {t: logical_fingerprint(con, f"SELECT * FROM {t}") for t in sorted(tables)}
agg_loaded = hashlib.sha256("".join(f"{t}:{loaded[t]}\n" for t in sorted(loaded)).encode()).hexdigest()
out["apt29_store"] = {"resolved_path": ap, "n_parquet": len(fs), "file_sha256": per, "files_aggregate_sha256": agg,
                      "as_loaded_logical_md5": loaded, "as_loaded_aggregate_sha256": agg_loaded,
                      "clock_fix_sql": H.APT_CLOCK_FIX}
# volume stores vs volume_levels.json
vl = json.load(open(os.path.join(HERE, "volume_levels.json")))
vol = {}
for k, lv in vl["levels"].items():
    d = os.path.join(HERE, "_work", f"vol{k}", "store_f"); c = duckdb.connect(":memory:"); c.execute("SET threads=7")
    lj = json.load(open(os.path.join(HERE, "_work", f"vol{k}", "level.json")))
    tabs, ok = {}, True
    for t, exp in lv["store_f"].items():
        p = os.path.join(d, t + ".parquet")
        got = logical_fingerprint(c, f"SELECT * FROM read_parquet('{p}')"); n = c.execute(f"select count(*) from read_parquet('{p}')").fetchone()[0]
        tabs[t] = {"rows": n, "md5": got, "match": got == exp["logical_fingerprint_md5"] and n == exp["rows"]}; ok &= tabs[t]["match"]
    gen_ok = lj["generator_fingerprint_sha256"] == lv["sha256_fingerprint"]
    chain_ok = lj["chain_rows_fingerprint_sha256"] == lv["chain_rows_fingerprint_sha256"]
    vol[k] = {"tables": tabs, "tables_match": ok, "level_json_generator_fingerprint_matches": gen_ok,
              "chain_rows_fingerprint_matches": chain_ok, "expected_fingerprint": lv["sha256_fingerprint"],
              "parquet_file_sha256": {f: sha(os.path.join(d, f)) for f in sorted(os.listdir(d)) if f.endswith(".parquet")}}
out["volume_stores"] = vol
json.dump(out, open(os.path.join(HERE, "hashes.json"), "w"), indent=1)
print("volume stores all match:", all(v["tables_match"] and v["level_json_generator_fingerprint_matches"] and v["chain_rows_fingerprint_matches"] for v in vol.values()))
