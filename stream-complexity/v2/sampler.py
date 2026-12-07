"""Harness fix 3 (STREAM-COMPLEXITY v2): sample moving parts every 10 s through a scored
trial, per arm, and summarise as median and max across samples (never an end-of-run
snapshot).

Frozen per-arm pattern list (inclusion rule identical for every arm):
  containers   running containers by exact name (docker ps), per arm
  in-container processes inside each of those containers (docker top)
  host procs   host processes whose argv contains a per-arm marker

Harness EXCLUDED for every arm: gen_corpus.py, the paced replayers/producers
(batch/land_microbatches.py, streaming/producer.py, feldera/replay_http.py,
v2/land_faulty.py, risingwave/replay_pg.py), compare/latency scripts and this sampler.

Units:
  engine_only        broker / engine / scheduler / job process = running containers of
                     the arm + host-side job processes (B's batch_job.py)
  engine_plus_sink   engine_only + the sink adapter that moves alerts to a file
                     (S: streaming/consume_alerts.py, F: feldera/drain_alerts.py, R: risingwave/drain_alerts.py;
                     B and BC write their own file, so they have none)
  v4 (2026-12-06, PRE-REG-stream-complexity-spark-rtm-2026-11-25): arm P = Kafka + Spark 4.3.0 RTM; its drain is
                     spark/consume_alerts_spark.py. Optional --cpu-set N-M adds a CPU reading over those host
                     CPUs (/proc/stat delta between samples) to each sample as "cpu_set"; absent without the flag.
"""

import argparse
import json
import os
import statistics
import subprocess
import time

ARMS = {
    "B": {"containers": [], "engine_host": ["batch/batch_job.py --in-dir {B_IN}"],
          "sink_host": []},
    "S": {"containers": ["smx-kafka", "smx-jobmanager", "smx-taskmanager"],
          "engine_host": [], "sink_host": ["streaming/consume_alerts.py"]},
    "F": {"containers": ["smx-feldera"], "engine_host": [],
          "sink_host": ["feldera/drain_alerts.py"]},
    "BC": {"containers": ["smx-bc-batch"], "engine_host": [], "sink_host": []},
    # v3 (2026-11-07): RisingWave standalone, one container; its subscription-cursor drain is the sink
    "R": {"containers": ["smx-risingwave"], "engine_host": [],
          "sink_host": ["risingwave/drain_alerts.py"]},
    # v4 (2026-12-06): Kafka + Spark RTM in local mode, one Spark container; Kafka counted as P's own
    "P": {"containers": ["smx-kafka", "smx-spark"], "engine_host": [],
          "sink_host": ["spark/consume_alerts_spark.py"]},
}


def sh(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=20).stdout
    except Exception:  # noqa: BLE001
        return ""


def cpu_ticks(cpus):
    """(busy, total) jiffies summed over the given CPU ids, from /proc/stat."""
    busy = total = 0
    for line in open("/proc/stat"):
        f = line.split()
        if f and f[0].startswith("cpu") and f[0][3:].isdigit() and int(f[0][3:]) in cpus:
            v = [int(x) for x in f[1:9]]
            idle = v[3] + v[4]
            busy += sum(v) - idle
            total += sum(v)
    return busy, total


def parse_cpus(spec):
    ids = set()
    for part in spec.split(","):
        a, _, b = part.partition("-")
        ids.update(range(int(a), int(b or a) + 1))
    return ids


def sample(arms, b_in, cpus=None, prev=None):
    running = set(sh(["docker", "ps", "--format", "{{.Names}}"]).split())
    ps = sh(["ps", "-eo", "pid,args"]).splitlines()[1:]
    out = {"wall": time.time()}
    if cpus:
        now = cpu_ticks(cpus)
        if now[1] > prev[1]:
            out["cpu_set"] = {"cpus": sorted(cpus),
                              "busy_pct": round(100.0 * (now[0] - prev[0]) / (now[1] - prev[1]), 2)}
        prev[:] = now
    for arm in arms:
        spec = ARMS[arm]
        conts = [c for c in spec["containers"] if c in running]
        procs = {}
        for c in conts:
            rows = sh(["docker", "top", c, "-eo", "pid,comm"]).splitlines()[1:]
            procs[c] = {"n": len(rows), "comms": sorted({r.split(None, 1)[1].strip()
                                                         for r in rows if len(r.split(None, 1)) > 1})}

        def match(markers):
            hits = []
            for line in ps:
                for m in markers:
                    m = m.replace("{B_IN}", b_in)
                    if m in line and "sampler.py" not in line:
                        hits.append(line.strip()[:160])
            return hits
        eh, sk = match(spec["engine_host"]), match(spec["sink_host"])
        out[arm] = {
            "containers": conts, "n_containers": len(conts),
            "in_container_processes": procs,
            "n_in_container_processes": sum(p["n"] for p in procs.values()),
            "engine_host": eh, "sink_host": sk,
            "engine_only": len(conts) + len(eh),
            "engine_plus_sink": len(conts) + len(eh) + len(sk),
        }
    return out


def summarise(path, arms):
    rows = [json.loads(line) for line in open(path) if line.strip()]
    res = {"n_samples": len(rows)}
    cpu = [r["cpu_set"]["busy_pct"] for r in rows if "cpu_set" in r]
    if cpu:
        res["cpu_set_busy_pct"] = {"cpus": next(r["cpu_set"]["cpus"] for r in rows if "cpu_set" in r),
                                    "median": statistics.median(cpu), "max": max(cpu), "n": len(cpu)}
    for arm in arms:
        a = {}
        for k in ("n_containers", "n_in_container_processes", "engine_only", "engine_plus_sink"):
            vals = [r[arm][k] for r in rows if arm in r]
            a[k] = {"median": statistics.median(vals) if vals else None,
                    "max": max(vals) if vals else None}
        comms = {}
        for r in rows:
            for c, p in r[arm]["in_container_processes"].items():
                comms.setdefault(c, set()).update(p["comms"])
        a["in_container_comms_seen"] = {c: sorted(v) for c, v in comms.items()}
        res[arm] = a
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", required=True)
    ap.add_argument("--stop-file", required=True)
    ap.add_argument("--arms", default="B,S,F,BC")
    ap.add_argument("--b-in", required=True, help="B arm's --in-dir, to tell it apart from BC")
    ap.add_argument("--interval", type=float, default=10.0)
    ap.add_argument("--summarise-only", action="store_true")
    ap.add_argument("--cpu-set", default=None, help="v4: host CPU ids to read busy%% over, e.g. 0-6")
    args = ap.parse_args()
    arms = args.arms.split(",")
    if not args.summarise_only:
        cpus = parse_cpus(args.cpu_set) if args.cpu_set else None
        prev = list(cpu_ticks(cpus)) if cpus else None
        with open(args.out, "a") as f:
            while not os.path.exists(args.stop_file):
                f.write(json.dumps(sample(arms, args.b_in, cpus, prev)) + "\n")
                f.flush()
                time.sleep(args.interval)
    summ = summarise(args.out, arms)
    with open(args.out.replace(".jsonl", "-summary.json"), "w") as f:
        json.dump(summ, f, indent=2)
    print(json.dumps({a: {k: v for k, v in summ[a].items() if k != "in_container_comms_seen"}
                      for a in arms}))
    if "cpu_set_busy_pct" in summ:
        print(json.dumps({"cpu_set_busy_pct": summ["cpu_set_busy_pct"]}))


if __name__ == "__main__":
    main()
