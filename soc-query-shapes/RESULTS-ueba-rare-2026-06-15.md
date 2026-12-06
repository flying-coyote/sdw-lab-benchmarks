---
type: evidence
title: "SOC Query-Shape Bench: UEBA Z-Score and Rare-Value Latency/Ranking on soc.conn (2026-06-15)"
created: 2026-06-15
tags: [ueba, soc-query-shapes, clickhouse, starrocks, trino, h-arch-02]
---

# SOC query-shape bench #2+3 — UEBA Z-score + rare-value (2026-06-15)

> **Rig stamp (back-stamped 2026-12-06, methodology [§7b](../BENCHMARKING-METHODOLOGY.md)).** Host: the lab Beelink (Ryzen 7 5800H, WSL2), as named in §7a; the file itself says where it records more. Clock state: file dated 2026-06-15, before the 2026-11-07 chrony fix, so the guest ran under timesyncd: absolute durations read about 4% short, and the container clock error is of unknown sign ([§7a](../BENCHMARKING-METHODOLOGY.md)). Ratios between arms measured in the same run are unaffected ([§7a](../BENCHMARKING-METHODOLOGY.md)). Windows power plan and engine versions are not restated here; where this file or its folder records them they stand. No measured number was changed by this stamp.

The other two external-review P4 backlog shapes, run across the 4 Iceberg-reading engines on the
shared `soc.conn` (10.3M, structured flow; aggregate output only). Each shape timed vs a flat
aggregation baseline to test P4's question: do these regimes reorder the engines the flagship ranked?
Tier B, single host (ejs).

- **UEBA volume Z-score** — two-level aggregation: hourly connection volume per host → per-host
  baseline mean/stddev → flag hosts whose peak hour is `Z = (peak-mean)/stddev > 3`.
- **rare-value / first-seen** — high-cardinality `count(DISTINCT)`: destinations contacted by exactly
  one source.

## Latency + ranking (the valid finding)

| engine | flat | UEBA (2-level agg) | UEBA / flat | rare (count-distinct) | rare / flat |
|---|---|---|---|---|---|
| ClickHouse-Iceberg | 0.037 s | 0.378 s | 10.3× | 1.255 s | 34.1× |
| StarRocks | 0.064 s | **0.207 s** | 3.2× | 1.303 s | 20.3× |
| Trino | 0.089 s | 0.421 s | 4.8× | 3.412 s | 38.5× |

(Dremio arm withheld under its benchmark-publication terms.)

- **flat ranking:** CH-Iceberg < StarRocks < Trino (ClickHouse wins flat single-level agg, as
  in the flagship).
- **UEBA ranking INVERTS the top:** StarRocks (0.207 s) < ClickHouse-Iceberg (0.378 s) <
  Trino. **StarRocks overtakes ClickHouse** on the two-level aggregation — an 82% gap, far above the
  3.2% CV, so claimable. *(corrected 2026-11-17: 3.2 is StarRocks' UEBA-over-flat ratio (`over_flat_x` in
  `results/ueba_rare.json`), not a CV. The UEBA CVs are 16.0% (StarRocks) and 15.0%
  (ClickHouse-Iceberg) over 5 trials; the 82% gap, 0.3775 / 0.2071 = 1.82, still clears them.)* This is the headline: the regime *does* reorder the leaders.
- **rare-value:** ClickHouse keeps the lead on the high-cardinality `count(DISTINCT)` (1.2552 s against 1.3034 s, a 3.8% lead inside ClickHouse-Iceberg's 8.9% CV, so the order is not claimable; noted 2026-11-22), and the
  StarRocks-overtakes-ClickHouse top-of-ranking inversion seen in UEBA does NOT recur here.

## What it means

P4 hypothesized that SOC query shapes beyond flat scan-aggregation can invert the engine ranking.
**Supported, but shape-specific:**
- the **window/lag** shape (beaconing, bench #1) did **not** invert the order;
- the **two-level aggregation** shape (UEBA) **does** — StarRocks overtakes ClickHouse, exactly the
  pattern from the engine-join bench (StarRocks wins multi-step relational/aggregation work, ClickHouse
  wins flat single-level scans). So the inversion isn't random; it tracks the **multi-step vs
  single-level** axis. This sharpens the engine-specialization / Matrix framing: ClickHouse for flat
  scans + single-level agg, StarRocks once the query gains a second aggregation/join level.

## Limitation (honest)

Both detections returned **0 rows** — synthetic `soc.conn` has no UEBA volume spikes and no
single-source destinations (resp_h is drawn from a small pool), so the *detection correctness* /
answer-equality is **unvalidated** for these two shapes (the reported "answer-equal" is the trivial
empty-set match — disregard it). The expensive aggregation still ran fully (HAVING filtered at the
end), so the **latency/ranking finding stands**. Detection-correctness with answer-equality was
demonstrated on planted ground truth in bench #1 (beaconing, 100% recall, exact cross-engine equality);
validating UEBA/rare the same way needs planted anomalies (a volume-spike host set + single-source
destinations) — owed if the detection arm is wanted. ClickHouse-Iceberg worked here (soc.conn is not
a fresh table, unlike the beacon-planted run). Gate before any hypothesis confidence move.
