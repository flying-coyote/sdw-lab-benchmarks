#!/usr/bin/env python3
"""POST-HOC statistics on the join cliff (not pre-registered; writing review ruling 6, 2026-12-28).

Reads only result files already in this folder and runs no engine. It asks three things of the
recorded trials from 2026-11-15 (contended) and 2026-11-16 (quiet):

  1. How large is the ClickHouse native slowdown on the joins that carry `c_nationkey = s_nationkey`
     (the cliff shape), against the same engine reading the same data over Iceberg, and is it a
     slowdown or a failure?
  2. Is there a general 4-table penalty inside the join_3to4 family, or is the cliff specific to
     that shape?
  3. How often does StarRocks fail `join_3to4_04`, by container state, and is that a failure or a
     slowdown?

Timing trials are runs with i >= 1 and no error (i = 0 is the discarded warmup). Failure counts use
every recorded attempt, warmup included, as RESULTS-QUIET-2026-11-16.md does.

Writes results/posthoc_join_cliff_stats.json. Needs numpy and scipy.

    python3 deterministic-routing-noncircular/posthoc_join_cliff_stats.py
"""
import json
import re
from pathlib import Path

import numpy as np
from scipy import stats

HERE = Path(__file__).resolve().parent
RUNS = {"contended_2026-11-15": HERE / "results", "quiet_2026-11-16": HERE / "results" / "quiet-2026-11-16"}
ARMS = ["starrocks", "clickhouse_iceberg", "clickhouse_native", "trino"]
CLIFF_PREDICATE = "c.c_nationkey = s.s_nationkey"
TIMEOUT_S = 300.0
N_BOOT = 20000
SEED = 20261228


def load():
    return {run: {arm: json.loads((p / f"raw_{arm}.json").read_text())["queries"] for arm in ARMS}
            for run, p in RUNS.items()}


def timed(rec):
    return [r["s"] for r in rec["runs"] if r["i"] >= 1 and "err" not in r]


def attempts(rec):
    return len(rec["runs"]), sum("err" in r for r in rec["runs"])


def boot_median_ci(x, rng):
    x = np.asarray(x)
    meds = np.median(rng.choice(x, size=(N_BOOT, len(x)), replace=True), axis=1)
    return [round(float(v), 4) for v in np.percentile(meds, [2.5, 97.5])]


def boot_ratio_ci(a, b, rng):
    a, b = np.asarray(a), np.asarray(b)
    ra = np.median(rng.choice(a, size=(N_BOOT, len(a)), replace=True), axis=1)
    rb = np.median(rng.choice(b, size=(N_BOOT, len(b)), replace=True), axis=1)
    return [round(float(v), 2) for v in np.percentile(ra / rb, [2.5, 97.5])]


def cliffs_delta(a, b):
    a, b = np.asarray(a)[:, None], np.asarray(b)[None, :]
    return float(((a > b).sum() - (a < b).sum()) / (a.size * b.size))


def mwu(a, b):
    return float(stats.mannwhitneyu(a, b, alternative="two-sided", method="exact").pvalue)


def clopper_pearson(k, n):
    lo = 0.0 if k == 0 else float(stats.beta.ppf(0.025, k, n - k + 1))
    hi = 1.0 if k == n else float(stats.beta.ppf(0.975, k + 1, n - k))
    return [round(lo, 3), round(hi, 3)]


def main():
    rng = np.random.default_rng(SEED)
    raw = load()
    corpus = {q["id"]: q for q in json.loads((HERE / "queries" / "corpus.json").read_text())["queries"]}
    joins = [i for i, q in corpus.items() if q["family"] in ("join_3to4", "join_5to6")]
    cliff_ids = [i for i in joins if CLIFF_PREDICATE in corpus[i]["sql"]]
    control_ids = [i for i in joins if i not in cliff_ids]
    n_tables = {i: len(re.findall(r"\bJOIN\b", corpus[i]["sql"])) + 1 for i in joins}
    out = {"note": "post-hoc, not pre-registered; analysis of existing trials only",
           "n_boot": N_BOOT, "seed": SEED, "cliff_shape_ids": cliff_ids, "control_ids": control_ids,
           "tables_per_query": n_tables, "runs": {}}

    for run, arms in raw.items():
        r = out["runs"][run] = {}

        # 1. per query, per arm: trials, median, bootstrap interval, failures
        per = r["per_query"] = {}
        for qid in joins:
            per[qid] = {}
            for arm in ARMS:
                rec = arms[arm][f"corpus:{qid}"]
                t = timed(rec)
                n_att, n_err = attempts(rec)
                per[qid][arm] = {"timed_trials": len(t), "attempts": n_att, "errors": n_err,
                                 "dnf": rec.get("dnf"),
                                 "median_s": round(float(np.median(t)), 4) if t else None,
                                 "median_ci95": boot_median_ci(t, rng) if len(t) >= 3 else None}

        # 1b. same engine, same data: native against Iceberg, per query
        pair = r["native_vs_iceberg"] = {}
        ratios = {}
        for qid in joins:
            nat, ice = timed(arms["clickhouse_native"][f"corpus:{qid}"]), timed(arms["clickhouse_iceberg"][f"corpus:{qid}"])
            if nat:
                ratios[qid] = float(np.median(nat) / np.median(ice))
                pair[qid] = {"ratio_of_medians": round(ratios[qid], 2), "ratio_ci95": boot_ratio_ci(nat, ice, rng),
                             "n": [len(nat), len(ice)], "mwu_exact_p": round(mwu(nat, ice), 4),
                             "cliffs_delta": cliffs_delta(nat, ice), "censored": False}
            else:  # native timed out on every attempt: ratio is a lower bound at the timeout
                ratios[qid] = TIMEOUT_S / float(np.median(ice))
                pair[qid] = {"ratio_of_medians": round(ratios[qid], 2), "censored": True,
                             "note": "native timed out on every attempt; ratio is a lower bound at 300 s"}
        a, b = [ratios[i] for i in cliff_ids], [ratios[i] for i in control_ids]
        r["cliff_shape_vs_control"] = {
            "unit": "one query, native/Iceberg ratio of medians (timeouts ranked at the 300 s bound)",
            "n": [len(a), len(b)], "cliff_ratio_range": [round(min(a), 1), round(max(a), 1)],
            "control_ratio_range": [round(min(b), 2), round(max(b), 2)],
            "mwu_exact_p": round(mwu(a, b), 5), "cliffs_delta": cliffs_delta(a, b)}

        # 2. 3-table against 4-table inside join_3to4, per arm, on per-query medians
        tab = r["three_vs_four_tables"] = {}
        fam = [i for i in joins if corpus[i]["family"] == "join_3to4"]
        for arm in ARMS:
            med = {i: per[i][arm]["median_s"] for i in fam if per[i][arm]["median_s"] is not None}
            t3, t4 = [v for i, v in med.items() if n_tables[i] == 3], [v for i, v in med.items() if n_tables[i] == 4]
            t4_plain = [v for i, v in med.items() if n_tables[i] == 4 and i not in cliff_ids]
            tab[arm] = {"n": [len(t3), len(t4)], "median_of_medians_s": [round(float(np.median(t3)), 3), round(float(np.median(t4)), 3)],
                        "mwu_exact_p": round(mwu(t4, t3), 4), "cliffs_delta": round(cliffs_delta(t4, t3), 3),
                        "four_table_without_cliff_shape_s": [round(v, 3) for v in t4_plain],
                        "excluded_no_timing": sorted(i for i in fam if i not in med)}

    # 3. StarRocks on join_3to4_04, by container state
    def count(runs):
        return len(runs), sum("err" in x for x in runs)

    q = "corpus:join_3to4_04"
    rerun = [x for x in json.loads((HERE / "results" / "posthoc_sr_rerun.json").read_text())["runs"] if x["id"] == "join_3to4_04"]
    probe = json.loads((RUNS["quiet_2026-11-16"] / "sr_attempts_probe.json").read_text())["runs"]
    fresh = json.loads((RUNS["quiet_2026-11-16"] / "sr_fresh_probe_posthoc.json").read_text())["runs"]
    main15, main16 = raw["contended_2026-11-15"]["starrocks"][q]["runs"], raw["quiet_2026-11-16"]["starrocks"][q]["runs"]
    states = {"11-15 fresh container, contended host (main pass)": main15,
              "11-15 same container restarted, contended host (post-hoc rerun)": rerun,
              "11-16 restarted 11-15 container, quiet host (main pass + probe)": main16 + probe,
              "11-16 freshly created container, quiet host (post-hoc probe)": fresh}
    sr = out["starrocks_join_3to4_04"] = {"by_state": {}}
    for name, runs in states.items():
        n, k = count(runs)
        ok = [x["s"] for x in runs if "err" not in x]
        bad = [x["s"] for x in runs if "err" in x]
        sr["by_state"][name] = {"attempts": n, "failures": k, "failure_rate_ci95_clopper_pearson": clopper_pearson(k, n),
                                "success_s_range": [min(ok), max(ok)] if ok else None,
                                "failure_s_range": [min(bad), max(bad)] if bad else None,
                                "error_kinds": sorted({re.search(r"Memory of (\w+) exceed limit", x["err"]).group(1) for x in runs if "err" in x})}
    n_w, k_w = count(main16 + probe)
    n_f, k_f = count(fresh)
    sr["fisher_exact_fresh_vs_warmed_quiet_p"] = float(stats.fisher_exact([[k_f, n_f - k_f], [k_w, n_w - k_w]])[1])
    n_all, k_all = count(main15 + rerun + main16 + probe + fresh)
    sr["all_attempts"] = {"attempts": n_all, "failures": k_all}
    s9 = [raw[run]["starrocks"]["corpus:join_3to4_09"]["runs"] for run in raw]
    sr["join_3to4_09_same_shape"] = {"attempts": sum(len(x) for x in s9) + 1, "failures": sum(count(x)[1] for x in s9),
                                     "note": "two main passes plus one post-hoc rerun on 11-15"}

    # ClickHouse native on the cliff shape: failure or slowdown
    ch = out["clickhouse_native_cliff_shape_outcomes"] = {}
    for run, arms in raw.items():
        for qid in cliff_ids + ["anchor:tpch_q5"]:
            rec = arms["clickhouse_native"][qid if ":" in qid else f"corpus:{qid}"]
            n, k = attempts(rec)
            ch.setdefault(qid, {})[run] = {"attempts": n, "timeouts": k, "completed_s": [x["s"] for x in rec["runs"] if "err" not in x]}

    dest = HERE / "results" / "posthoc_join_cliff_stats.json"
    dest.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
