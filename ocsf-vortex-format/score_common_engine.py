"""Scores results-1.5.3.json and results-2.0.1.json against P1-P6 and the falsifiers exactly as frozen.
Run: python -I -B score_common_engine.py [results_dir]  -> scorecard.json + printed table.
Interpretations (fixed here, before any timed trial): ratio = Parquet median / Vortex median.
'gap' = |ratio-1| (relative gap of the slower arm over the faster) in percent; compared with the larger arm CV.
Either arm's final CV > 10% -> INDETERMINATE for that query. P6 = both versions' P1 ratios in the P1 band AND both
P2 ratios in the P2 band. P3 is reported and excluded from the headline (freeze ruling)."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
D = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "results-common-engine-2026-12-05")
R = {v: json.load(open(os.path.join(D, f"results-{v}.json"))) for v in ("2.0.1", "1.5.3")}
BANDS = {"needle": (1.3, 3.0), "scan": (0.8, 1.25)}

def q(v, name):
    a = R[v]["arms"].get(name)
    if not a:
        return None
    P, V = a["P"], a["V"]
    ratio = P["median_ms"] / V["median_ms"]
    gap = abs(ratio - 1) * 100 if ratio >= 1 else abs(1 / ratio - 1) * 100
    cvmax = max(P["final_cv_pct"], V["final_cv_pct"])
    return {"P_median_ms": P["median_ms"], "V_median_ms": V["median_ms"], "P_cv": P["final_cv_pct"], "V_cv": V["final_cv_pct"],
            "ratio_P_over_V": round(ratio, 3), "gap_pct": round(gap, 1), "cv_max": cvmax,
            "gap_exceeds_both_cv": gap > cvmax, "indeterminate_cv_gt_10": bool(P["indeterminate"] or V["indeterminate"]),
            "reran": [k for k in ("P", "V") if a[k]["rerun_ms"] is not None]}

S = {"status": {v: R[v]["status"] for v in R}, "voids": {v: {"attempts": R[v]["attempts"], "voids": R[v]["voids"],
     "by_arm": R[v]["void_by_arm"]} for v in R}, "queries": {}, "predictions": {}, "falsifiers": {}}
for v in R:
    for n in ("needle", "scan", "write"):
        S["queries"][f"{v}/{n}"] = q(v, n)
p = S["predictions"]; f = S["falsifiers"]
def inband(v, n):
    x = S["queries"][f"{v}/{n}"]
    return None if x is None else (BANDS[n][0] <= x["ratio_P_over_V"] <= BANDS[n][1])
p["P1_needle_2.0.1"] = {"hit": inband("2.0.1", "needle"), "detail": S["queries"]["2.0.1/needle"]}
p["P2_scan_2.0.1"] = {"hit": inband("2.0.1", "scan"), "detail": S["queries"]["2.0.1/scan"]}
for v in R:
    m = R[v]["meta"]
    if "size_bytes" in m:
        sb = m["size_bytes"]
        p[f"P3_size_{v}"] = {"parquet": sb["P"], "vortex": sb["V"], "P_over_V": round(sb["P"] / sb["V"], 3),
                             "vortex_larger": sb["V"] > sb["P"], "note": "excluded from headline by freeze ruling"}
    w = S["queries"][f"{v}/write"]
    if w:
        p[f"P4_write_{v}"] = {"hit": w["V_median_ms"] > w["P_median_ms"], "detail": w}
    pe = [m.get("p5_pre"), m.get("p5_post")]
    ok = all(all(x[k] for k in x if k.endswith("_ok")) for e in pe if e for x in e.values()) and not any("P5" in s for s in R[v]["findings"])
    p[f"P5_equality_{v}"] = {"hit": ok}
p["P6_version"] = {"hit": all(x is True for x in (inband("1.5.3", "needle"), inband("2.0.1", "needle"), inband("1.5.3", "scan"), inband("2.0.1", "scan"))),
                   "needle_in_band": {v: inband(v, "needle") for v in R}, "scan_in_band": {v: inband(v, "scan") for v in R}}
for v in R:
    nd, sc = S["queries"][f"{v}/needle"], S["queries"][f"{v}/scan"]
    if nd is None or sc is None:
        continue
    def verdict(x, tests):
        if x["indeterminate_cv_gt_10"]:
            return "INDETERMINATE (CV>10% after re-run)"
        hits = [name for name, t in tests if t(x)]
        return "FALSIFIED: " + ", ".join(hits) if hits else "not falsified"
    f[f"needle_{v}"] = verdict(nd, [("P/V<1.0", lambda x: x["ratio_P_over_V"] < 1.0),
                                    ("gap smaller than larger CV", lambda x: not x["gap_exceeds_both_cv"])])
    f[f"scan_confound_{v}"] = verdict(sc, [("scan P/V>1.5 with gap>both CVs", lambda x: x["ratio_P_over_V"] > 1.5 and x["gap_exceeds_both_cv"])])
    f[f"scan_opposite_{v}"] = verdict(sc, [("scan P/V<0.67", lambda x: x["ratio_P_over_V"] < 0.67)])
json.dump(S, open(os.path.join(D, "scorecard.json"), "w"), indent=1, default=str)
print(json.dumps(S, indent=1, default=str))
