---
type: evidence
title: "BENCH-E Default-Config Large-Scan Results — DuckLake vs Iceberg at 10M Rows"
created: 2026-06-05
tags: [ducklake, iceberg, large-scan, read-performance, ocsf-read-scan, tier-b]
---

# BENCH-E — DuckLake vs Iceberg large-scan reads (results)

> **Rig stamp (back-stamped 2026-12-06, methodology [§7b](../../BENCHMARKING-METHODOLOGY.md)).** Host: the lab Beelink (Ryzen 7 5800H, WSL2), as named in §7a; the file itself says where it records more. Clock state: file dated 2026-06-05, before the 2026-11-07 chrony fix, so the guest ran under timesyncd: absolute durations read about 4% short, and the container clock error is of unknown sign ([§7a](../../BENCHMARKING-METHODOLOGY.md)). Ratios between arms measured in the same run are unaffected ([§7a](../../BENCHMARKING-METHODOLOGY.md)). Windows power plan and engine versions are not restated here; where this file or its folder records them they stand. No measured number was changed by this stamp.

**Tier B.** 10,000,000-row OCSF corpus materialized in both formats and read by the same
engine (DuckDB). Latencies are medians with coefficient of variation. **This is the default-config
comparison and is confounded**: the two writers differ in codec and per-column encoding (pyiceberg
ZSTD/dictionary vs DuckDB ZSTD/PLAIN), so the gap mixes the writer's compression with the format. See
[PARITY.md](PARITY.md) (matched codec) and [SAME-FILES.md](SAME-FILES.md) (byte-identical data) for the
controlled result that isolates the format — where the read difference collapses to ~parity.

| query | Iceberg ms (cv) | DuckLake ms (cv) | Iceberg/DuckLake |
|---|---|---|---|
| full_count | 2 (4%) | 4 (2%) | 0.43× |
| filtered | 9 (3%) | 11 (2%) | 0.84× |
| topn_src | 346 (5%) | 278 (2%) | 1.25× |
| byte_rollup | 47 (10%) | 22 (9%) | 2.18× |

- Storage: Iceberg 133 MB · DuckLake 216 MB
- Answers identical across both formats: **True**

## Reading

Read by one engine over the same logical data, the two formats return identical answers — they are
interchangeable on *correctness*. The latency column is where the format's read path shows: the
ratio is the cost (or saving) of the format on each scan shape at this scale, not an engine
difference. That is the read-side complement to BENCH-D's write-contract finding, and the pairing is
the H-DUCKLAKE-02 trade-off: which format you reach for depends on the write pattern (BENCH-D) and
the read latency here, not on one being universally better. Tier B, single machine; the magnitudes
are this host's, the answer-equality and the relative shape are the transferable findings.
