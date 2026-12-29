#!/usr/bin/env python3
"""RULING 6 STATISTICS RUN 2026-12-28: analysis (post-hoc, not pre-registered). Host-side, needs numpy + scipy.
Same methods as posthoc_join_cliff_stats.py (PR #10): 95% percentile bootstrap (seed 20261228, 20,000 resamples),
exact Mann-Whitney U, Cliff's delta, Clopper-Pearson on failure rates, Fisher's exact test.
Writes results/ruling6-2026-12-28/analysis.json."""
import json
from pathlib import Path

import numpy as np
from scipy import stats

import posthoc_join_cliff_stats as P

HERE = Path(__file__).resolve().parent
D = HERE / "results" / "ruling6-2026-12-28"
TAGS = ["clickhouse_iceberg", "clickhouse_native_nostats", "clickhouse_native_stats"]


def main():
    rng = np.random.default_rng(P.SEED)
    raw = {t: json.loads((D / f"raw_{t}.json").read_text()) for t in TAGS if (D / f"raw_{t}.json").exists()}
    # 2026-12-29: raw_clickhouse_iceberg.json was deleted by the run_ruling6.run tag==arm bug; only the
    # per-query medians in its log survive, so native/iceberg ratios below are point estimates without CIs.
    ice_log = {}
    import re
    for line in (HERE / "logs" / "ruling6-2026-12-28" / "run_clickhouse_iceberg.log").read_text().splitlines():
        m = re.match(r"\s+(\S+): median ([\d.]+)s cv ([\d.]+)% OK", line)
        if m:
            ice_log[m.group(1)] = {"median_s": float(m.group(2)), "cv_pct": float(m.group(3))}
    corpus = {q["id"]: q for q in json.loads((HERE / "queries" / "corpus.json").read_text())["queries"]}
    joins = [i for i, q in corpus.items() if q["family"] in ("join_3to4", "join_5to6")]
    cliff = [i for i in joins if P.CLIFF_PREDICATE in corpus[i]["sql"]]
    control = [i for i in joins if i not in cliff]
    keys = [f"corpus:{i}" for i in cliff] + ["anchor:tpch_q5"] + [f"corpus:{i}" for i in control]
    out = {"note": "post-hoc, not pre-registered", "n_boot": P.N_BOOT, "seed": P.SEED,
           "versions": {t: raw[t].get("engine_version") for t in raw},
           "iceberg_raw_lost": "clickhouse_iceberg" not in raw,
           "cliff_shape_ids": cliff, "control_ids": control, "per_query": {}, "voids": []}
    ratio = {"nostats": {}, "stats": {}}
    for k in keys:
        recs = {t: raw[t]["queries"][k] for t in raw}
        tm = {t: P.timed(r) for t, r in recs.items()}
        row = {}
        for t, r in recs.items():
            n, e = P.attempts(r)
            row[t] = {"timed": len(tm[t]), "attempts": n, "errors": e, "dnf": r.get("dnf"),
                      "median_s": r.get("median_s"), "cv_pct": r.get("cv_pct"),
                      "matches_oracle": r.get("matches_oracle"),
                      "median_ci95": P.boot_median_ci(tm[t], rng) if len(tm[t]) >= 3 else None}
            if r.get("dnf") or r.get("matches_oracle") is False:
                out["voids"].append({"query": k, "pass": t, "dnf": r.get("dnf"),
                                     "matches_oracle": r.get("matches_oracle"), "error": r.get("error")})
        ice = tm.get("clickhouse_iceberg")
        if ice is None and k in ice_log:
            row["clickhouse_iceberg"] = {"source": "log median only (raw trials lost)", **ice_log[k]}
        for tag, t in (("nostats", "clickhouse_native_nostats"), ("stats", "clickhouse_native_stats")):
            nat = tm[t]
            if ice is None and k in ice_log:
                im = ice_log[k]["median_s"]
                ratio[tag][k] = (float(np.median(nat)) if nat else P.TIMEOUT_S) / im
                row[f"native_vs_iceberg_{tag}"] = {"ratio": round(ratio[tag][k], 2), "ratio_ci95": None,
                                                   "censored": not nat, "iceberg_median_from": "log"}
            elif nat and ice:
                ratio[tag][k] = float(np.median(nat) / np.median(ice))
                row[f"native_vs_iceberg_{tag}"] = {"ratio": round(ratio[tag][k], 2),
                                                   "ratio_ci95": P.boot_ratio_ci(nat, ice, rng), "censored": False}
            elif ice:
                ratio[tag][k] = P.TIMEOUT_S / float(np.median(ice))
                row[f"native_vs_iceberg_{tag}"] = {"ratio": round(ratio[tag][k], 2), "censored": True,
                                                   "note": "native timed out on every attempt; lower bound at 300 s"}
        a, b = tm["clickhouse_native_stats"], tm["clickhouse_native_nostats"]
        if a and b:
            row["stats_vs_nostats"] = {"ratio": round(float(np.median(a) / np.median(b)), 3),
                                       "ratio_ci95": P.boot_ratio_ci(a, b, rng), "mwu_exact_p": round(P.mwu(a, b), 4),
                                       "cliffs_delta": P.cliffs_delta(a, b)}
        out["per_query"][k] = row
    for tag in ("nostats", "stats"):
        ca = [ratio[tag][f"corpus:{i}"] for i in cliff if f"corpus:{i}" in ratio[tag]]
        co = [ratio[tag][f"corpus:{i}"] for i in control if f"corpus:{i}" in ratio[tag]]
        out[f"cliff_vs_control_{tag}"] = {"n": [len(ca), len(co)],
                                          "cliff_ratio_range": [round(min(ca), 2), round(max(ca), 2)],
                                          "control_ratio_range": [round(min(co), 2), round(max(co), 2)],
                                          "mwu_exact_p": round(P.mwu(ca, co), 5), "cliffs_delta": P.cliffs_delta(ca, co)}
    # StarRocks join_3to4_04 on freshly created containers
    sr = out["starrocks_join_3to4_04_fresh"] = {"per_container": {}}
    allruns = []
    for f in sorted(D.glob("sr_fresh_c*.json")):
        runs = json.loads(f.read_text())["runs"]
        allruns += runs
        k = sum("err" in x for x in runs)
        sr["per_container"][f.stem.replace("sr_fresh_", "")] = {
            "attempts": len(runs), "failures": k, "failure_rate_ci95_clopper_pearson": P.clopper_pearson(k, len(runs)),
            "oracle_mismatches": sum(x.get("matches_oracle") is False for x in runs),
            "errors": sorted({x["err"][:120] for x in runs if "err" in x})}
    n, k = len(allruns), sum("err" in x for x in allruns)
    sr["pooled"] = {"attempts": n, "failures": k, "failure_rate_ci95_clopper_pearson": P.clopper_pearson(k, n) if n else None}
    if n:  # against the 11-16 warmed-container record (0 of 11) and the 11-16 fresh probe (5 of 5)
        sr["fisher_vs_1116_warmed_0_of_11_p"] = float(stats.fisher_exact([[k, n - k], [0, 11]])[1])
        sr["fisher_vs_1116_fresh_5_of_5_p"] = float(stats.fisher_exact([[k, n - k], [5, 0]])[1])
    (D / "analysis.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
