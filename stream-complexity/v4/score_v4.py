"""STREAM-COMPLEXITY v4 scorer (PRE-REG-stream-complexity-spark-rtm-2026-11-25). New file; v2 and v3 scoring are untouched.

Per trial (`--trial DIR`): three-arm gate, knowable-to-alert latency for every arm, window-close latency,
P update-vs-duplicate split from the raw topic dump, the cpuset 0-6 CPU reading. `--axes` prints the Kafka-slice
and recovery-step checks. Importable: knowable_baseline(), classify_raw(), knowable_latencies().

Knowable-to-alert: the baseline is the scheduled replay time of the event that first makes the window qualify,
the 5th failure (status == "failure") for that (user, src_ip, window) key, replay_start + (time - BASE_EPOCH) / RF;
latency = alert_emit_wall_ts - that time, using the FIRST row each arm wrote for the key. A value below 0 means the
alert landed before the 5th failure was scheduled, which is a harness error for any arm.
Update re-emissions vs raw engine duplicates: P runs in update mode, so a row for a key with a higher failure_count than
any earlier row is an update re-emission; a row whose count is not above one already seen is a raw duplicate.
"""
import argparse, json, os, re, statistics, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from compare_answers import canonical_window_start  # noqa: E402
sys.path.insert(0, os.path.join(ROOT, "..", "lib"))
from common import BASE_EPOCH  # noqa: E402

WINDOW_S = 60
KAFKA_SLICE_FROZEN = 68
EVENTS = os.path.join(ROOT, "data", "events.jsonl")


def _load(p):
    return [json.loads(x) for x in open(p) if x.strip()] if os.path.exists(p) else []


def knowable_baseline(events_path=EVENTS):
    """{(user, src_ip, window_start): event_time_of_5th_failure} for keys with >= 5 failures."""
    times = {}
    for line in open(events_path):
        e = json.loads(line)
        if e.get("status") != "failure":
            continue
        k = (e["user"], e["src_ip"], (e["time"] // WINDOW_S) * WINDOW_S)
        times.setdefault(k, []).append(e["time"])
    return {k: sorted(v)[4] for k, v in times.items() if len(v) >= 5}


def knowable_latencies(rows, base, rs, rf):
    first = {}
    for r in sorted(rows, key=lambda r: r["alert_emit_wall_ts"]):
        first.setdefault((r["user"], r["src_ip"], canonical_window_start(r["window_start"])), r)
    out = []
    for k, r in first.items():
        if k in base:
            out.append(round(r["alert_emit_wall_ts"] - (rs + (base[k] - BASE_EPOCH) / rf), 4))
    return sorted(out)


def summ(xs):
    if not xs:
        return {"n": 0}
    return {"n": len(xs), "min_s": xs[0], "median_s": round(statistics.median(xs), 4), "max_s": xs[-1],
            "n_negative": sum(1 for x in xs if x < 0)}


def classify_raw(rows):
    """rows in topic log order -> {n_raw, n_distinct_keys, n_update_reemissions, n_raw_duplicates}."""
    seen, upd, dup = {}, 0, 0
    for r in rows:
        k = (r["user"], r["src_ip"], canonical_window_start(r["window_start"]))
        c = r["failure_count"]
        if k in seen:
            if c > seen[k]:
                upd += 1
            else:
                dup += 1
        seen[k] = max(c, seen.get(k, 0))
    return {"n_raw": len(rows), "n_distinct_keys": len(seen), "n_update_reemissions": upd, "n_raw_duplicates": dup}


def load_raw(path):
    out = []
    for x in open(path) if os.path.exists(path) else []:
        x = x.strip()
        if x.startswith("{"):
            try:
                out.append(json.loads(x))
            except ValueError:
                pass
    return out


def window_close(rows, rs, rf):
    xs = sorted(round(r["alert_emit_wall_ts"] - (rs + (r["window_end"] - BASE_EPOCH) / rf), 4) for r in rows)
    return summ(xs)


def trial(d):
    cmp = json.load(open(f"{d}/compare.json")) if os.path.exists(f"{d}/compare.json") else None
    rs = float(open(f"{d}/replay_start_epoch").read())
    lat = json.load(open(f"{d}/latency.json")) if os.path.exists(f"{d}/latency.json") else {}
    rf = lat.get("replay_factor")
    res = {"gate_pass": cmp["gate_pass"] if cmp else None, "replay_factor": rf}
    if cmp:
        res["arms"] = {a: {k: v[k] for k in ("n_rows", "n_distinct_keys", "n_missing", "n_extra", "n_duplicate_keys")}
                       for a, v in cmp["arms"].items()}
    if rf:
        base = knowable_baseline()
        files = {"B": "alerts-batch.jsonl", "S": "alerts-stream.jsonl", "P": "alerts-spark.jsonl"}
        res["knowable_to_alert"] = {a: summ(knowable_latencies(_load(f"{d}/{f}"), base, rs, rf)) for a, f in files.items()}
        res["window_close_to_alert_P"] = window_close(_load(f"{d}/alerts-spark.jsonl"), rs, rf)
        res["knowable_sane"] = all(v.get("n", 0) > 0 and v["n_negative"] == 0 for v in res["knowable_to_alert"].values())
    raw = load_raw(f"{d}/alerts-spark-raw.jsonl")
    if raw:
        res["P_raw_topic"] = classify_raw(raw)
    sm = f"{d}/samples-summary.json"
    if os.path.exists(sm):
        s = json.load(open(sm))
        res["cpu_set_busy_pct"] = s.get("cpu_set_busy_pct")
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--trial")
    ap.add_argument("--axes", action="store_true")
    a = ap.parse_args()
    if a.trial:
        r = trial(a.trial)
        json.dump(r, open(f"{a.trial}/score-v4.json", "w"), indent=2)
        print(json.dumps(r, indent=1))
    if a.axes:
        cx = json.load(open(os.path.join(ROOT, "results", "v2", "complexity-v2.json")))
        print(json.dumps(cx.get("config_surface", {}).get("P", "run measure_complexity_v2.py --out <path> first"), indent=1))


if __name__ == "__main__":
    main()
