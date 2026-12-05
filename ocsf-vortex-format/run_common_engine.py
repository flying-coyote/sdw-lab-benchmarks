"""Common-engine Vortex vs Parquet (DuckDB reads both). Implements
PRE-REG-vortex-common-engine-2026-12-05.md incl. "Freeze rulings" (1,000,000 rows only; step-test void rule primary).

  taskset -c 0-6 <venv>/bin/python -I -B run_common_engine.py --version 2.0.1 [--fingerprint-only | --smoke]

Decision rules live here, in code, before the harness hash: interleaved P,V trials; 1 warmup + 7 timed per arm;
write 5 trials; CV>5% -> one batch re-run of that arm, CV>10% after it -> INDETERMINATE; void = clock step >=10 ms
during the trial (clockprobe.py) or chronyd count change; re-run cap 2 per slot (3rd void stops); stop if >25% of
trials (after at least 8) are void; stop at 24 GB RSS; stop on extension hash mismatch / answer inequality.
chronyc tracking is recorded before and after every trial (clock-*.txt) and parsed as the second view only.
"""
import argparse
import hashlib
import json
import os
import resource
import statistics
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
sys.path.insert(0, HERE)
import duckdb  # noqa: E402
import numpy as np  # noqa: E402
import pyarrow as pa  # noqa: E402
import pyarrow.compute as pc  # noqa: E402
import pyarrow.parquet as papq  # noqa: E402
import common  # noqa: E402
import clockprobe  # noqa: E402

OUT_DEFAULT = os.path.join(HERE, "results-common-engine-2026-12-05")
WORK_DEFAULT = os.path.join(HERE, "_work", "common-engine")
EXPECT_EXT = {"1.5.3": "544b563", "2.0.1": "89091fc7df"}
HASHED = ["PRE-REG-vortex-common-engine-2026-12-05.md", "run_common_engine.py", "clockprobe.py",
          "score_common_engine.py", "requirements-common-engine.txt"]
TRIALS, WRITE_TRIALS, CV_RERUN, CV_INDET = 7, 5, 5.0, 10.0
VOID_STOP_FRAC, VOID_STOP_MIN = 0.25, 8
RSS_STOP_KB = 24 * 1024 * 1024
N_FULL = 1_000_000


class Stop(Exception):
    pass


def build_table(N):
    # VERBATIM from run.py build_table() (run.py is not edited and imports vortex-data, so it is copied, not imported).
    import numpy as np
    rs = np.random.default_rng(common.MASTER_SEED + 7)
    times = np.sort(common.BASE_EPOCH * 1000 + rs.integers(0, 86_400_000, N, dtype=np.int64))   # ~1 day, ordered+jitter
    octets = rs.integers(0, 256, (N, 3)).tolist()
    src_ip = [f"10.{a}.{b}.{c}" for a, b, c in octets]
    ports = np.array([80, 443, 22, 53, 3389, 445, 8080, 3306, 1433, 8443], dtype=np.int32)
    weights = np.array([20, 25, 8, 10, 5, 7, 6, 4, 3, 2], dtype=float); weights /= weights.sum()
    dst = ports[rs.choice(len(ports), N, p=weights)]
    return pa.table({
        "time": pa.array(times, pa.int64()),
        "class_uid": pa.array(np.full(N, 4001, dtype=np.int32)),
        "activity_id": pa.array(rs.integers(1, 7, N, dtype=np.int32)),
        "src_ip": pa.array(src_ip),
        "dst_port": pa.array(dst),
        "bytes_out": pa.array(rs.integers(0, 5_000_000, N, dtype=np.int64)),
    })


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def cv_pct(xs):
    if len(xs) < 2:
        return 0.0
    m = sum(xs) / len(xs)
    return statistics.pstdev(xs) / m * 100.0 if m > 0 else 0.0


def utcnow():
    t = time.time()
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t)) + f".{int((t % 1) * 1e6):06d}Z"


def chrony_snapshot():
    try:
        r = subprocess.run(["chronyc", "tracking"], capture_output=True, text=True, timeout=5)
        txt, rc = r.stdout + r.stderr, r.returncode
    except Exception as e:  # noqa: BLE001
        txt, rc = repr(e), -1
    n = subprocess.run(["pgrep", "-c", "chronyd"], capture_output=True, text=True).stdout.strip()
    off = None
    for line in txt.splitlines():
        if line.startswith("System time"):
            try:
                v = float(line.split(":")[1].split()[0])
                off = -v if "slow" in line else v
            except Exception:  # noqa: BLE001
                pass
    return {"utc": utcnow(), "rc": rc, "text": txt, "chronyd_count": int(n or 0), "offset_s": off}


class Bench:
    def __init__(self, a):
        self.a = a
        self.ver = a.version
        self.out = a.out
        self.work = a.work
        self.N = a.n
        os.makedirs(self.out, exist_ok=True)
        os.makedirs(self.work, exist_ok=True)
        self.rows = []
        self.findings = []
        self.attempts = 0
        self.voids = 0
        self.jsonl = open(os.path.join(self.out, f"trials-{self.ver}.jsonl"), "a")
        self.probe_tsv = os.path.join(self.out, f"clockprobe-{self.ver}.tsv")
        self.probe = None

    # ---- setup ------------------------------------------------------------------------------------------
    def verify_pins(self):
        assert duckdb.__version__ == self.ver, (duckdb.__version__, self.ver)
        assert sys.version.startswith("3.12.3"), sys.version
        assert pa.__version__ == "26.0.1" and np.__version__ == "2.5.5"
        if self.a.smoke or self.a.fingerprint_only:
            return
        shp = os.path.join(self.out, "common-engine.sha256")
        if not os.path.exists(shp):
            raise Stop("no common-engine.sha256 before timed trials")
        for line in open(shp):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            h, name = line.split(None, 1)
            p = os.path.join(self.out if name.startswith("corpus-fingerprint") else HERE, name.strip())
            if sha256_of(p) != h:
                raise Stop(f"hash mismatch {name}")

    def connect(self):
        con = duckdb.connect()
        con.execute(f"SET temp_directory='{self.work}/tmp'")
        con.execute("SET threads=7")
        con.execute("LOAD vortex")
        ext = con.execute("select extension_version from duckdb_extensions() where extension_name='vortex'").fetchall()[0][0]
        if ext != EXPECT_EXT[self.ver]:
            raise Stop(f"vortex extension hash {ext} != {EXPECT_EXT[self.ver]}")
        self.ext = ext
        self.con = con
        return con

    def truth(self, t):
        dst = t["dst_port"].to_numpy()
        m = dst == 3389
        bo = t["bytes_out"].to_numpy()
        u, c = np.unique(dst, return_counts=True)
        gb = []
        for k in u:
            mk = dst == k
            gb.append((int(k), int(mk.sum()), int(bo[mk].sum())))
        T = {"n": t.num_rows, "needle": (int(m.sum()), int(bo[m].sum())),
             "scan": (t.num_rows, int(bo.sum()), pc.max(t["src_ip"]).as_py()), "groupby": gb}
        return T

    # ---- trial machinery --------------------------------------------------------------------------------
    def start_probe(self):
        self.probe = subprocess.Popen([sys.executable, "-I", "-B", os.path.join(HERE, "clockprobe.py"), self.probe_tsv])
        t0 = time.time()
        while len(clockprobe.read_probe(self.probe_tsv)) < 3:
            if time.time() - t0 > 15:
                raise Stop("probe did not start")
            time.sleep(0.5)

    def stop_probe(self):
        if self.probe:
            self.probe.terminate()
            self.probe.wait()

    def trial(self, arm, phase, slot, fn, check=None):
        """Run one timed trial with void gating. fn() -> result; check(result) -> bool (answer equality).
        Returns the non-void row; up to 2 re-runs of a void slot, a third void stops the bench."""
        for attempt in range(3):
            if resource.getrusage(resource.RUSAGE_SELF).ru_maxrss > RSS_STOP_KB:
                raise Stop("RSS above 24 GB")
            tag = f"{self.ver}-{arm}-{phase}-s{slot}-a{attempt}".replace("/", "_")
            b = chrony_snapshot()
            m0 = time.monotonic_ns()
            t0 = time.perf_counter()
            res = fn()
            dt = (time.perf_counter() - t0) * 1000.0
            m1 = time.monotonic_ns()
            a = chrony_snapshot()
            ok = True if check is None else bool(check(res))
            # wait for the probe to bracket the trial (next sample at or after m1)
            t_w = time.time()
            pj = None
            while True:
                pj = clockprobe.trial_check(clockprobe.read_probe(self.probe_tsv), m0, m1)
                if pj is not None:
                    break
                if time.time() - t_w > 8:
                    raise Stop("probe produced no bracketing sample")
                time.sleep(0.1)
            count_changed = not (b["chronyd_count"] == a["chronyd_count"] == self.chronyd0)
            reasons = []
            if pj["step_void"]:
                reasons.append("clock-step>=10ms")
            if pj["gap_void"]:
                reasons.append("probe-gap>10s")
            if count_changed:
                reasons.append("chronyd-count-changed")
            flag10 = any((s["offset_s"] is None) or abs(s["offset_s"]) >= 0.010 or s["rc"] != 0 for s in (b, a))
            row = {"version": self.ver, "arm": arm, "phase": phase, "slot": slot, "attempt": attempt,
                   "ms": round(dt, 3), "answer_ok": ok, "void": bool(reasons), "void_reasons": reasons,
                   "probe": pj, "chronyd_count": [b["chronyd_count"], a["chronyd_count"], self.chronyd0],
                   "second_view_chronyc_10ms_flag": flag10,
                   "chronyc_offset_s": [b["offset_s"], a["offset_s"]], "utc_start": b["utc"], "mono_ns": [m0, m1]}
            with open(os.path.join(self.out, f"clock-{tag}.txt"), "w") as f:
                f.write(f"== BEFORE {b['utc']} rc={b['rc']} chronyd_count={b['chronyd_count']}\n{b['text']}\n")
                f.write(f"== AFTER {a['utc']} rc={a['rc']} chronyd_count={a['chronyd_count']}\n{a['text']}\n")
                f.write(f"== probe {json.dumps(pj)}\n== void={bool(reasons)} {reasons}\n")
            self.rows.append(row)
            self.jsonl.write(json.dumps(row) + "\n"); self.jsonl.flush()
            self.attempts += 1
            if not ok:
                raise Stop(f"P5 answer inequality in {arm}")
            if reasons:
                self.voids += 1
                if self.attempts >= VOID_STOP_MIN and self.voids / self.attempts > VOID_STOP_FRAC:
                    raise Stop(f"more than a quarter of trials void ({self.voids}/{self.attempts})")
                continue
            return row
        raise Stop(f"third void on {arm} {phase} slot {slot}")

    def batch(self, arms, phase, n, fns, checks):
        """arms: list of arm names interleaved (e.g. P,V). Returns {arm: [ms,...]}."""
        got = {a: [] for a in arms}
        for s in range(n):
            for a in arms:
                got[a].append(self.trial(a, phase, s, fns[a], checks.get(a))["ms"])
        return got

    def gated(self, q, arms, n, fns, checks):
        """CV gating: batch1 interleaved; any arm CV>5% gets one re-run of that arm; final = re-run batch."""
        res = {a: {"batch1_ms": None, "cv1": None, "rerun_ms": None, "cv_rerun": None} for a in arms}
        b1 = self.batch(arms, "batch1", n, fns, checks)
        for a in arms:
            res[a]["batch1_ms"], res[a]["cv1"] = b1[a], round(cv_pct(b1[a]), 2)
        for a in arms:
            if res[a]["cv1"] > CV_RERUN:
                rr = self.batch([a], "rerun", n, fns, checks)[a]
                res[a]["rerun_ms"], res[a]["cv_rerun"] = rr, round(cv_pct(rr), 2)
        for a in arms:
            r = res[a]
            fin = r["rerun_ms"] if r["rerun_ms"] is not None else r["batch1_ms"]
            fcv = r["cv_rerun"] if r["rerun_ms"] is not None else r["cv1"]
            r.update(final_ms=fin, final_cv_pct=fcv, median_ms=round(statistics.median(fin), 3),
                     indeterminate=fcv > CV_INDET)
        return res

    # ---- main -------------------------------------------------------------------------------------------
    def run(self):
        self.verify_pins()
        t = build_table(self.N)
        con = self.connect()
        con.register("arrow_t", t)
        con.execute("CREATE TABLE t AS SELECT * FROM arrow_t")
        T = self.truth(t)
        fp_table = common.logical_fingerprint(con, "SELECT * FROM t")
        meta = {"version": self.ver, "python": sys.version.split()[0], "pyarrow": pa.__version__, "numpy": np.__version__,
                "extension": self.ext, "n": self.N, "corpus_fingerprint": fp_table,
                "needle_truth": T["needle"], "scan_truth": [T["scan"][0], T["scan"][1], T["scan"][2]],
                "taskset": os.sched_getaffinity(0).__len__(), "threads": 7, "smoke": self.a.smoke,
                "started_utc": utcnow()}
        if self.N == N_FULL:
            assert T["needle"][0] == 55758 and T["scan"][1] == 2_500_934_248_063, (T["needle"], T["scan"][1])
        fpf = os.path.join(self.out, f"corpus-fingerprint-{self.ver}.txt")
        if self.a.fingerprint_only:
            with open(fpf, "w") as f:
                f.write(f"n={self.N}\nduckdb={self.ver}\nvortex_ext={self.ext}\nneedle={T['needle']}\nfingerprint={fp_table}\n")
            print(open(fpf).read())
            return
        if not self.a.smoke:
            rec = open(fpf).read()
            if f"fingerprint={fp_table}" not in rec:
                raise Stop("corpus fingerprint differs from recorded")
        ddir = os.path.join(self.work, f"data-{self.ver}")
        os.makedirs(ddir, exist_ok=True)
        P, V = os.path.join(ddir, "t.parquet"), os.path.join(ddir, "t.vortex")
        for p in (P, V):
            if os.path.exists(p):
                os.unlink(p)
        con.execute(f"COPY t TO '{P}' (FORMAT parquet, COMPRESSION zstd)")
        con.execute(f"COPY t TO '{V}' (FORMAT vortex)")
        src = {"P": f"read_parquet('{P}')", "V": f"read_vortex('{V}')"}
        meta["size_bytes"] = {"P": os.path.getsize(P), "V": os.path.getsize(V)}
        pf = papq.ParquetFile(P).metadata
        meta["parquet_footer"] = {"row_groups": pf.num_row_groups, "codec": pf.row_group(0).column(0).compression,
                                  "created_by": pf.created_by}
        meta["vortex_functions"] = [r[0] for r in con.execute(
            "select distinct function_name from duckdb_functions() where function_name ilike '%vortex%'").fetchall()]

        def eq_block(tag):
            e = {}
            for f in ("P", "V"):
                s = src[f]
                cnt = con.execute(f"select count(*) from {s}").fetchall()[0][0]
                nd = tuple(con.execute(f"select count(*), sum(bytes_out) from {s} where dst_port=3389").fetchall()[0])
                gb = [tuple(r) for r in con.execute(
                    f"select dst_port, count(*), sum(bytes_out) from {s} group by 1 order by 1").fetchall()]
                fp = common.logical_fingerprint(con, f"SELECT * FROM {s}")
                e[f] = {"count_ok": cnt == T["n"], "needle_ok": nd == T["needle"], "groupby_ok": gb == T["groupby"],
                        "fingerprint": fp, "fingerprint_ok": fp == fp_table}
                if not all(v for k, v in e[f].items() if k.endswith("_ok")):
                    self.findings.append(f"P5 FAIL ({tag}) format {f}: {e[f]}")
            return e
        meta["p5_pre"] = eq_block("pre")
        if self.findings:
            self.finish(meta, {}, "P5-answer-inequality")
            return
        self.chronyd0 = chrony_snapshot()["chronyd_count"]
        meta["chronyd_count_at_start"] = self.chronyd0
        self.start_probe()
        status, arms = "complete", {}
        try:
            qs = {"needle": (lambda s: f"SELECT count(*), sum(bytes_out) FROM {s} WHERE dst_port = 3389",
                             lambda r: tuple(r[0]) == T["needle"]),
                  "scan": (lambda s: f"SELECT count(*), sum(bytes_out), max(src_ip) FROM {s}",
                           lambda r: tuple(r[0]) == T["scan"])}
            for q, (mk, chk) in qs.items():
                fns = {f: (lambda f=f: con.execute(mk(src[f])).fetchall()) for f in ("P", "V")}
                for f in ("P", "V"):        # one warmup per arm, answer-checked
                    if not chk(fns[f]()):
                        raise Stop(f"P5 answer inequality in warmup {q}/{f}")
                arms[q] = self.gated(q, ["P", "V"], TRIALS, fns, {"P": chk, "V": chk})
            # write time: fresh output file each, from the in-memory table
            wp = {"P": ("parquet", ", COMPRESSION zstd", os.path.join(ddir, "w.parquet")),
                  "V": ("vortex", "", os.path.join(ddir, "w.vortex"))}
            sizes = {"P": [], "V": []}

            def wfn(f):
                def _w():
                    fmt, extra, path = wp[f]
                    if os.path.exists(path):
                        os.unlink(path)
                    con.execute(f"COPY t TO '{path}' (FORMAT {fmt}{extra})")
                    sizes[f].append(os.path.getsize(path))
                    return path
                return _w
            arms["write"] = self.gated("write", ["P", "V"], WRITE_TRIALS, {f: wfn(f) for f in ("P", "V")}, {})
            meta["write_size_bytes"] = sizes
            meta["p5_post"] = eq_block("post")
            if self.findings:
                status = "P5-answer-inequality"
        except Stop as e:
            status = f"STOPPED: {e}"
            self.findings.append(status)
        finally:
            self.stop_probe()
        self.finish(meta, arms, status)

    def finish(self, meta, arms, status):
        meta["finished_utc"] = utcnow()
        meta["peak_rss_kb"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        by_arm = {}
        for r in self.rows:
            k = r["arm"]
            d = by_arm.setdefault(k, {"attempts": 0, "void": 0, "void_step_only_clean_but_10ms_flag": 0,
                                      "void_literal_50ms_flag": 0})
            d["attempts"] += 1
            d["void"] += r["void"]
            d["void_step_only_clean_but_10ms_flag"] += (not r["void"]) and r["second_view_chronyc_10ms_flag"]
            d["void_literal_50ms_flag"] += r["probe"]["literal_50ms_flag"]
        res = {"meta": meta, "status": status, "findings": self.findings, "arms": arms, "void_by_arm": by_arm,
               "attempts": self.attempts, "voids": self.voids, "rows": self.rows}
        with open(os.path.join(self.out, f"results-{self.ver}.json"), "w") as f:
            json.dump(res, f, indent=1, default=str)
        print(status, "attempts", self.attempts, "voids", self.voids)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", required=True)
    ap.add_argument("--n", type=int, default=N_FULL)
    ap.add_argument("--out", default=OUT_DEFAULT)
    ap.add_argument("--work", default=WORK_DEFAULT)
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--fingerprint-only", action="store_true")
    a = ap.parse_args()
    if a.smoke:
        a.n = a.n if a.n != N_FULL else 20000
        assert os.path.abspath(a.out) != OUT_DEFAULT, "smoke must not write to the results dir"
    while os.getloadavg()[0] > 4.0:
        print("load", os.getloadavg()[0], "waiting"); time.sleep(15)
    b = Bench(a)
    try:
        b.run()
    except Stop as e:
        print("STOP:", e)
        b.stop_probe()
        b.findings.append(f"STOPPED: {e}")
        b.finish({"version": a.version}, {}, f"STOPPED: {e}")
        sys.exit(3)


if __name__ == "__main__":
    main()
