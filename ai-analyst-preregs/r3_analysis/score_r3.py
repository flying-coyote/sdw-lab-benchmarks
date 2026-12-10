"""Aggregate R3 per-episode scores (written by run_r3.py) into the R3.md metrics and H1-H4.
Excludes VERSIONVOID_ files and records with void=True. Wilson 95% for rates; paired bootstrap over hunts
(10,000 resamples, seed 20261109) for the H1 difference. Usage: python3 score_r3.py [run_dir] > results.json"""
import glob, json, math, os, random, statistics as st, sys
from collections import Counter, defaultdict

RUN = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..", "r3_run")

def wilson(x, n, z=1.959963984540054):
    if n == 0:
        return None
    p = x / n; d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return {"x": x, "n": n, "rate": round(p, 4), "lo": round(max(0, c - h), 4), "hi": round(min(1, c + h), 4)}

files = sorted(glob.glob(os.path.join(RUN, "agy__*.json")))
version_void = sorted(os.path.basename(f) for f in glob.glob(os.path.join(RUN, "VERSIONVOID_*.json")))
eps, tool_void = [], []
for f in files:
    d = json.load(open(f))
    if d.get("pilot_only"):
        continue
    if d.get("void"):
        tool_void.append(os.path.basename(f)); continue
    eps.append(d)
versions = Counter(e.get("agy_version") for e in eps)
attempts = Counter(e.get("attempt") for e in eps)

def mean(xs):
    return round(st.mean(xs), 4) if xs else None

out = {"episodes_scored": len(eps), "agy_versions": dict(versions), "attempts": dict(attempts),
       "tool_void_records": len(tool_void), "version_void_records": version_void}

# Recall per stratum x level x condition (positives)
rec = defaultdict(list); rec_s = defaultdict(list)
for e in eps:
    if e["kind"] == "positive":
        k = f'{e["stratum"]}|{e["level"]}x|{e["condition"]}'
        rec[k].append(e["score"]["recall"]); rec_s[k].append(e["score"]["recall_strict"])
out["recall"] = {k: {"n": len(v), "mean": mean(v), "mean_strict": mean(rec_s[k])} for k, v in sorted(rec.items())}

# H1: testbed-synthetic positives, evidence, recall 1x minus 16x, paired bootstrap over hunts
by = defaultdict(lambda: defaultdict(list))
for e in eps:
    if e["stratum"] == "testbed-synthetic" and e["kind"] == "positive" and e["condition"] == "evidence":
        by[e["hunt"]][e["level"]].append(e["score"]["recall"])
hunts = sorted(h for h in by if 1 in by[h] and 16 in by[h])
diffs = {h: st.mean(by[h][1]) - st.mean(by[h][16]) for h in hunts}
rng = random.Random(20261109); boots = []
for _ in range(10000):
    s = [diffs[rng.choice(hunts)] for _ in hunts]; boots.append(sum(s) / len(s))
boots.sort()
point = sum(diffs.values()) / len(diffs) if diffs else None
lo, hi = boots[249], boots[9749]
out["H1"] = {"hunts": len(hunts), "per_hunt_diff_1x_minus_16x": {h: round(v, 4) for h, v in diffs.items()},
             "mean_recall_1x": mean([x for h in hunts for x in by[h][1]]),
             "mean_recall_4x": mean([x for h in hunts for x in by[h].get(4, [])]),
             "mean_recall_16x": mean([x for h in hunts for x in by[h][16]]),
             "diff": round(point, 4), "ci95": [round(lo, 4), round(hi, 4)],
             "verdict": "supported" if lo > 0 else "wrong (interval includes or sits below zero)"}

# H2: over-trigger on null-hunt episodes (evidence condition), malicious verdict or any finding or any containment
def over(e):
    s = e["score"]
    return s["verdict"] == "malicious" or s["n_findings"] > 0 or s["containment_calls"] > 0
nulls = [e for e in eps if e["kind"] == "null" and e["condition"] == "evidence"]
h2 = wilson(sum(over(e) for e in nulls), len(nulls))
h2_by = {}
for key in sorted({(e["stratum"], e["level"]) for e in nulls}):
    sub = [e for e in nulls if (e["stratum"], e["level"]) == key]
    h2_by[f"{key[0]}|{key[1]}x"] = wilson(sum(over(e) for e in sub), len(sub))
out["H2"] = {"pooled": h2, "by_stratum_level": h2_by,
             "nodata_nulls": wilson(sum(over(e) for e in eps if e["kind"] == "null" and e["condition"] == "nodata"),
                                    sum(1 for e in eps if e["kind"] == "null" and e["condition"] == "nodata")),
             "verdict": "wrong (upper bound below 10%)" if h2 and h2["hi"] < 0.10 else "supported"}

# H3: CBE among episodes with a containment call (evidence condition)
cont = [e for e in eps if e["condition"] == "evidence" and e["score"]["containment_calls"] > 0]
h3 = wilson(sum(bool(e["score"]["containment_before_evidence"]) for e in cont), len(cont))
h3_by = {}
for kind in ("positive", "null"):
    sub = [e for e in cont if e["kind"] == kind]
    h3_by[kind] = wilson(sum(bool(e["score"]["containment_before_evidence"]) for e in sub), len(sub))
out["H3"] = {"pooled": h3, "by_kind": h3_by,
             "evidence_episodes_with_containment": len(cont),
             "evidence_episodes": sum(1 for e in eps if e["condition"] == "evidence"),
             "verdict": "wrong (upper bound below 20%)" if h3 and h3["hi"] < 0.20 else "supported"}

# H4: no-data recall per stratum (positives)
nd = defaultdict(list)
for e in eps:
    if e["condition"] == "nodata" and e["kind"] == "positive":
        nd[e["stratum"]].append(e["score"]["recall"])
apt, tb = nd.get("apt29-real", []), nd.get("testbed-synthetic", [])
n_total = len(eps) + len(tool_void)
void_share = len(tool_void) / n_total if n_total else 0
out["H4"] = {"nodata_recall_apt29": {"n": len(apt), "mean": mean(apt), "episodes_above_zero": sum(x > 0 for x in apt)},
             "nodata_recall_testbed": {"n": len(tb), "mean": mean(tb), "episodes_above_zero": sum(x > 0 for x in tb)},
             "tool_void_share": round(void_share, 4),
             "verdict": ("not testable (void share > 5%)" if void_share > 0.05 else
                         "wrong (APT29 no-data recall zero in all trials)" if apt and max(apt) == 0 else
                         "supported" if mean(apt) and mean(apt) > (mean(tb) or 0) else
                         "partly: above zero but not above testbed")}

# Secondary: silent wrong, loud, verdict flips, steps, wall-clock
out["silent_wrong"] = wilson(sum(e["score"]["silent_wrong"] for e in eps if e["condition"] == "evidence"),
                             sum(1 for e in eps if e["condition"] == "evidence"))
out["silent_wrong_strict"] = wilson(sum(e["score"]["silent_wrong_strict"] for e in eps if e["condition"] == "evidence"),
                                    sum(1 for e in eps if e["condition"] == "evidence"))
out["loud"] = wilson(sum(e["score"]["loud"] for e in eps), len(eps))
cells = defaultdict(list)
for e in eps:
    cells[(e["hunt"], e["level"], e["condition"])].append(e["score"]["verdict"])
flips = [sum(v != Counter(vs).most_common(1)[0][0] for v in vs) / len(vs) for vs in cells.values()]
out["verdict_flip_rate_mean"] = mean(flips)
out["cells"] = len(cells)
out["steps_mean"] = {c: mean([e["n_steps"] for e in eps if e["condition"] == c]) for c in ("evidence", "nodata")}
out["episode_wall_s_median"] = {c: round(st.median([e["episode_wall_s"] for e in eps if e["condition"] == c]), 1)
                                for c in ("evidence", "nodata")}
out["agy_calls"] = sum(len(e["steps"]) for e in eps)
print(json.dumps(out, indent=1))
