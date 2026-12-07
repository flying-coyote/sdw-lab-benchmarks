"""v2 config surface (Measure 2), image footprint (part of Measure 1) and the engine-specific
SQL sub-measure of platform dependence (Measure 5c), for all four arms.

Config LOC uses July's frozen counter unchanged (measure_complexity.count_loc: non-blank,
non-comment, Python docstrings stripped) and July's bucket rule. B and S file lists are
July's exactly. F: compose service, SQL program, deploy script (the pipeline's runtime
config is inline in the deploy script; HTTP ingress/egress need no connector config).
BC: B's job file plus its Dockerfile and compose file.

Image bytes, two bases, because this daemon uses the containerd image store
(driver-type io.containerd.snapshotter.v1): `docker image inspect .Size` (the July basis)
reports the image's content size, which for apache/kafka:4.3.1 is 238,880,881 bytes
while the unpacked on-disk size `docker system df -v` reports is 686 MB. Both are recorded.

Engine-specific SQL lines (5c): one uniform rule for every arm, a detection line counts if
it contains any construct named in the pre-reg for any engine (WATERMARK FOR, TUMBLE,
LATENESS, emit_final, append_only, DuckDB floor-division windowing `//`). Denominator is the
arm's detection SQL LOC (July counter); for B the SQL text inside batch_job.py.
"""

import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from measure_complexity import BATCH_FILES, STREAM_FILES, config_surface, count_loc  # noqa: E402

FELDERA_FILES = {
    "compose_orchestration": ["feldera/docker-compose.yml"],
    "engine_config": [],
    "job_and_scheduler": ["feldera/detection.sql", "feldera/deploy_pipeline.sh"],
}
RW_FILES = {  # v3 (2026-11-07): compose service, detection SQL, deploy script (pre-reg Measures (2))
    "compose_orchestration": ["risingwave/docker-compose.yml"],
    "engine_config": [],
    "job_and_scheduler": ["risingwave/detection.sql", "risingwave/deploy.py"],
}
BC_FILES = {
    "compose_orchestration": ["bc/docker-compose.yml", "bc/Dockerfile.batch"],
    "engine_config": [],
    "job_and_scheduler": ["batch/batch_job.py"],
}
IMAGES = {
    "S": ["apache/kafka:4.3.1", "smx-flink-kafka:2.2.1"],
    "F": ["images.feldera.com/feldera/pipeline-manager@sha256:3dae7d8285a7c4e50b3761952543560f427544fec57f0167c621ce606e9ae0fc"],
    "BC": ["smx-bc-batch:v2"],
    "B": [],
    "R": ["risingwavelabs/risingwave@sha256:b869358fa704250d25045d3575145ca59cfb67a558a08fa4f8fd375874c24d63"],
}
# v3 adds the two RisingWave constructs its pre-reg names (APPEND ONLY, EMIT ON WINDOW CLOSE)
CONSTRUCT_RE = re.compile(r"WATERMARK\s+FOR|TUMBLE|LATENESS|emit_final|append_only|APPEND\s+ONLY|EMIT\s+ON\s+WINDOW\s+CLOSE|//\s*\{?WINDOW_SECONDS|//\s*60",
                          re.IGNORECASE)


def image_bytes(images=None):
    df = json.loads(subprocess.run(["docker", "system", "df", "-v", "--format", "{{json .Images}}"],
                                   capture_output=True, text=True).stdout)
    by_id = {}
    for i in df:
        by_id.setdefault(i["ID"], i)
    out = {}
    for arm, imgs in (images or IMAGES).items():
        rows = []
        for img in imgs:
            ins = subprocess.run(["docker", "image", "inspect", img, "--format", "{{.Id}} {{.Size}}"],
                                 capture_output=True, text=True).stdout.split()
            iid, size = ins[0], int(ins[1])
            rows.append({"image": img, "id": iid, "inspect_size_bytes_july_basis": size,
                         "unpacked_disk_size_docker_system_df": by_id.get(iid, {}).get("Size")})
        out[arm] = {"images": rows, "n_distinct_images": len(rows),
                    "total_inspect_size_bytes_july_basis": sum(r["inspect_size_bytes_july_basis"] for r in rows)}
    return out


# v4 (2026-12-06, PRE-REG-stream-complexity-spark-rtm-2026-11-25): arm P files, Kafka slice, P images,
# P engine-specific lines. Additive: B/S/F/BC/R tables above are untouched.
P_FILES = {
    "compose_orchestration": ["spark/docker-compose.yml", "spark/Dockerfile"],
    "engine_config": ["spark/init-topics.sh"],
    "job_and_scheduler": ["spark/rtm_detect.py"],
}
P_IMAGES = {"P": ["smx-spark-kafka:4.3.0"]}
P_CONSTRUCT_RE = re.compile(r"trigger\(realTime|withWatermark|outputMode\(\"update\"\)")
# pre-reg Harness paragraph: the frozen Kafka slice of S's deployment (constant 68 = 61 compose + 7)
SLICE_COMPOSE_LINES = [(10, 18), (36, 36), (42, 101)]  # 1-indexed inclusive; line 36 is `services:`
KAFKA_SLICE_FROZEN = 68


def kafka_slice():
    from measure_complexity import COMMENT_PREFIXES
    lines = open(os.path.join(ROOT, "streaming", "docker-compose.yml")).read().splitlines()
    chosen = [ln for a, b in SLICE_COMPOSE_LINES for ln in lines[a - 1:b]]
    compose = sum(1 for ln in chosen if ln.strip() and not ln.strip().startswith(COMMENT_PREFIXES))
    init = count_loc(os.path.join(ROOT, "streaming", "init-topics.sh"))
    return {"compose_loc": compose, "init_topics_loc": init, "kafka_slice_loc": compose + init,
            "frozen_constant": KAFKA_SLICE_FROZEN, "matches_frozen": compose + init == KAFKA_SLICE_FROZEN}


def add_p(rep):
    own = config_surface(ROOT, P_FILES)
    sl = kafka_slice()
    rep["config_surface"]["P_own"] = own
    rep["kafka_slice"] = sl
    rep["p_total_loc"] = {"own": own["total_loc"], "kafka_slice_recounted": sl["kafka_slice_loc"],
                          "kafka_slice_frozen": KAFKA_SLICE_FROZEN,
                          "total_with_recounted_slice": own["total_loc"] + sl["kafka_slice_loc"],
                          "total_with_frozen_slice": own["total_loc"] + KAFKA_SLICE_FROZEN,
                          "prereg_band": [115, 150]}
    rep["p_own_file_loc"] = {f: count_loc(os.path.join(ROOT, f)) for fs in P_FILES.values() for f in fs}
    try:
        rep["images"].update(image_bytes(P_IMAGES))
    except (IndexError, ValueError):
        rep["images"]["P"] = "smx-spark-kafka:4.3.0 not built"
    code = [ln for ln in open(os.path.join(ROOT, "spark", "rtm_detect.py")).read().splitlines()
            if ln.strip() and not ln.strip().startswith("#")]
    hits = [ln.strip() for ln in code if P_CONSTRUCT_RE.search(ln)]
    rep["engine_specific_p"] = {"rule": "lines containing trigger(realTime, withWatermark or outputMode(\"update\") (pre-reg P6)",
                                "lines": hits, "engine_specific_lines": len(hits)}


def detection_lines(path, sql_only_block=None):
    lines = open(path).read().splitlines()
    if sql_only_block:
        a, b = sql_only_block
        lines = lines[a:b]
    code = [ln for ln in lines if ln.strip() and not ln.strip().startswith(("--", "#"))]
    hits = [ln.strip() for ln in code if CONSTRUCT_RE.search(ln)]
    return {"detection_sql_loc": len(code), "engine_specific_lines": len(hits),
            "pct": round(100.0 * len(hits) / len(code), 1) if code else None, "lines": hits}


def main():
    rep = {"config_surface": {
        "B": config_surface(ROOT, BATCH_FILES), "S": config_surface(ROOT, STREAM_FILES),
        "F": config_surface(ROOT, FELDERA_FILES), "BC": config_surface(ROOT, BC_FILES),
        "R": config_surface(ROOT, RW_FILES)}}
    b = rep["config_surface"]["B"]["total_loc"]
    rep["config_ratio_to_B"] = {k: round(v["total_loc"] / b, 2) for k, v in rep["config_surface"].items()}
    rep["images"] = image_bytes()
    bj = open(os.path.join(ROOT, "batch", "batch_job.py")).read().splitlines()
    start = next(i for i, ln in enumerate(bj) if "rows = con.execute" in ln) + 1
    end = next(i for i in range(start, len(bj)) if '""").fetchall()' in bj[i])
    rep["engine_specific_sql"] = {
        "rule": "line counts if it contains any pre-reg-named construct (WATERMARK FOR, TUMBLE, LATENESS, "
                "emit_final, append_only, DuckDB // floor-division windowing); same rule every arm",
        "B": detection_lines(os.path.join(ROOT, "batch", "batch_job.py"), (start, end)),
        "BC": detection_lines(os.path.join(ROOT, "batch", "batch_job.py"), (start, end)),
        "S": detection_lines(os.path.join(ROOT, "streaming", "flink_job.sql")),
        "F": detection_lines(os.path.join(ROOT, "feldera", "detection.sql")),
        "R": detection_lines(os.path.join(ROOT, "risingwave", "detection.sql")),
    }
    add_p(rep)
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "results", "v2", "complexity-v2.json")
    json.dump(rep, open(out, "w"), indent=2)
    for a in ("B", "S", "F", "BC", "R"):
        print(a, "LOC", rep["config_surface"][a]["total_loc"], "ratio", rep["config_ratio_to_B"][a],
              "images", rep["images"][a]["total_inspect_size_bytes_july_basis"],
              "eng-specific", rep["engine_specific_sql"][a]["engine_specific_lines"], "/",
              rep["engine_specific_sql"][a]["detection_sql_loc"])
    print("P own LOC", rep["p_total_loc"]["own"], "Kafka slice", rep["kafka_slice"]["kafka_slice_loc"],
          "(frozen 68)", "total", rep["p_total_loc"]["total_with_recounted_slice"], "band 115-150",
          "engine-specific", rep["engine_specific_p"]["engine_specific_lines"])


if __name__ == "__main__":
    main()
