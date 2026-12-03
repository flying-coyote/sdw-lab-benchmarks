# OCSF flattening-fidelity benchmark

A small, reproducible benchmark for one question: when you flatten semi-structured
security logs (CloudTrail, OCSF) into fixed columns or roll them up to a coarse
grain, which detections silently break, and which queries are unaffected?

It is the first-party measurement behind the essay
[*Flattening away your detection logic*](https://securitydataworks.com/writing/ocsf/flattening-anti-pattern),
which until now carried the grain/time argument as a **Tier-D** claim — a thesis
and a proposed measurement, not a result. This repository runs the measurement.

## What it measures

Three failure modes, each on its own deterministic synthetic corpus, each scored
against a known ground truth by running the *same* detection logic over a lossy
schema and a fidelity-preserving schema:

1. **Absence-vs-NULL collapse → silent detection miss.** For events without
   session context, CloudTrail has no `mfaAuthenticated` key at all (AWS documents a `"false"` value only
   where session context exists), and the corpus models that absence.
   Flattening coerces absence to NULL, so the natural translation
   `WHERE mfa = 'false'` matches nothing and the privilege-escalation alert
   returns zero. The preserved store (Variant/JSON) keeps absence queryable.
2. **Grain loss → timing query destroyed, volumetric query exact.** A
   `(src, dst, 5-minute)` rollup keeps counts and byte totals but discards
   individual event times. The generator plants beacons (regular 60s) and benign decoys with
   identical per-bucket volume and payload, separable only on inter-arrival
   jitter, and show the rollup can no longer tell them apart while answering
   routine volumetric queries exactly.
3. **Floating timestamps → cross-zone correlation lost.** Cross-source attack
   chains truly within a 5-minute window, with sources in real timezones. Drop
   the zone offset and the cross-zone chains scatter hours apart, so the
   correlation window silently misses them.

## Results (DuckDB 1.5.3, seed 20260601)

| Failure mode | Lossy schema | Preserved schema | Measured or by construction |
|---|---|---|---|
| Absence→NULL, privilege-esc recall | **0.00** (naive `mfa = 'false'` query; 100% silent miss) | **1.00** | by construction: absent and NULL are the same value once flattened, and a NULL-aware query on the same flattened table also scores 1.00 |
| Grain, beacon-hunt F1 (8 beacons / 16 decoys) | **0.50** | **1.00** | by construction: the coarse F1 equals 2 / (2 + decoy-to-beacon ratio), and the ratio is set to 2 |
| Floating time, cross-zone correlation recall | **~0.46–0.50** | **1.00** | by construction: recall equals 1 minus the cross-zone fraction (92 of 200 and 499 of 1,000 chains are same-zone) |

*(corrected 2026-11-17: the table used to present the three lossy numbers as measured recall without the
right-hand column. Each one follows from how its corpus was built, which the parameter sweep and the
honesty boundary below already say; the table now carries it. The 0.00 in the first row is the naive
query, not the flattened schema as such, since `results/RESULTS.md` shows the NULL-aware flattened query
recovering every planted positive.)*

The grain and routine results are split so the asymmetry is visible: the same
rollup that halves beacon-hunt F1 answers bytes-per-host and pair-count queries
*exactly* (matched to the row). Full per-scale numbers in
[`results/RESULTS.md`](results/RESULTS.md); machine-readable in
[`results/results.json`](results/results.json).

## Parameter sweep — the two corpus-dependent magnitudes, as curves (2026-06-14)

Two of the headline numbers are corpus parameters, not constants, so a point
estimate invites a "you picked the number" rebuttal. `param_sweep.py` measures
each as a curve across its driving parameter and across 8 seeds, and both land on
a clean closed form (DuckDB 1.5.3; machine-readable in
[`results/param_sweep.json`](results/param_sweep.json)). Mode 1 is not swept — it
is 100% by construction.

**Mode 2 (grain) — coarse beacon-hunt F1 = 2/(2 + decoy-to-beacon ratio).** The
coarse detector flags any pair with a steady per-bucket count, and beacons and
decoys are *both* steady 5/bucket by construction, so it cannot separate them and
its F1 is fixed by the ratio alone — measured equal to the closed form at every
point, with the seed leaving it unmoved (CV ≈ 0):

| decoy : beacon ratio | coarse F1 (8 seeds, min–max) | predicted 2/(2+r) | atomic (preserved) F1 |
|--:|--:|--:|--:|
| 0.5 | 0.800 (0.800–0.800) | 0.800 | 1.000 |
| 1 | 0.667 (0.667–0.667) | 0.667 | 1.000 |
| **2** (v1) | **0.500** | 0.500 | 1.000 |
| 3 | 0.400 (0.400–0.400) | 0.400 | 1.000 |
| 4 | 0.333 (0.333–0.333) | 0.333 | 1.000 |

The published 0.50 is the ratio-2 point; the fidelity-preserving atomic store
holds F1 = 1.0 at every ratio. So the loss is real and predictable — it is the
*shape* (coarse collapses on the decoy ratio, atomic does not) that travels, and
the magnitude reads off the ratio.

**Mode 3 (floating time) — correlation recall = 1 − cross-zone fraction.** A
cross-zone chain can never re-correlate once the offset is dropped (the four
zones differ by ≥ 1 h, far past the 5-minute window), and same-zone chains always
survive, so floating recall is one minus the fraction of chains that are
cross-zone; the only seed noise is the binomial draw of that count (n = 1000):

| cross-zone fraction | floating recall (mean, 95% CI) | UTC (preserved) recall |
|--:|--:|--:|
| 0.00 | 1.000 | 1.00 |
| 0.25 | 0.755 [0.748, 0.762] | 1.00 |
| **0.50** (v1) | **0.506** [0.498, 0.514] | 1.00 |
| 0.75 | 0.259 [0.251, 0.267] | 1.00 |
| 1.00 | 0.000 | 1.00 |

The published ~0.46–0.50 is the cross-zone-fraction-0.5 point; the UTC store holds
recall = 1.0 throughout. Both magnitudes are now reported as the curves they are,
and the parameter-independent finding — the lossy store collapses on the corpus
parameter while the preserved store stays at 1.0 — is what the essay should carry.

## Honesty boundary

This is **Tier B**: a reproducible, first-party, controlled measurement on a
*synthetic* corpus. It is not production telemetry and makes no production claim.
The corpus is built to isolate one mechanism at a time, so the corpus *is* the
argument — read [`METHODOLOGY.md`](METHODOLOGY.md) before trusting any number.
Two magnitudes are corpus parameters, not universal constants, and are labelled
as such there: the grain F1 figure scales with the decoy-to-beacon ratio, and the
floating-time recall tracks the cross-zone fraction. The absence→NULL miss is the
one structural result — it is 100% by construction, because absence and NULL are
the same byte once the column is flattened.

The preserved store uses DuckDB's JSON functions to stand in for **Iceberg V3's
Variant type**, which is the production answer the essay recommends; DuckDB is the
local, reproducible analog, not the deployment target.

## What would have made it fail

Nothing in the three headline cells, which are closed forms of the corpus parameters, and the bench says
so; what it demonstrates is the mechanism and the direction. The routine half of mode 2 (bytes-per-host
and pair counts) comes back exact, matched to the row, because the rollup keeps the summed fields, so it
checks the rollup's implementation rather than whether routine queries survive coarsening in general,
the same reading `../bench-a-context-collapse/` gives its routine query R4. The fair baseline in mode 1 is the NULL-aware translation over the same flattened table,
which recovers everything, so the loss there belongs to the naive query a translator would write.

## Pre-registration

None. No file in the folder records a design frozen before the run.

## Reproduce

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r ../requirements.txt
python run.py
```

`run.py` runs each benchmark twice and asserts the output is byte-identical
before writing results — the determinism check behind the Tier-B label. Same
code, same seed, same numbers, every run; two independent processes here produced
the identical results digest `4e201f70464eeacb`.

## Layout

```
benchmarks/absence_null.py   failure mode 1
benchmarks/grain.py          failure mode 2
benchmarks/timestamps.py     failure mode 3
run.py                       run all three, verify determinism, write results/
results/                     RESULTS.md + results.json (generated)
```

The seeds, fixed time anchor, and scoring helpers live in the repo-level
[`../lib/common.py`](../lib/common.py), shared with the other benchmarks.

## Related: OCSF field-mapping fidelity (C1)

A separate benchmark — OCSF field-mapping completeness and lossiness across six
real vendor schemas (Okta, CrowdStrike, Palo Alto PAN-OS, Cisco ASA, Cisco
Umbrella, Zscaler ZIA) into OCSF 1.8.0 — lives in
[`../ocsf-mapping-fidelity/`](../ocsf-mapping-fidelity/). It is **scored** against
the real shipped schemas (not a synthetic corpus); see its
[`results/RESULTS.md`](../ocsf-mapping-fidelity/results/RESULTS.md) for the
per-source typed / coerced / unmapped breakdown.

## Hypothesis mapping

Advances **H-OCSF-CONTEXT-COLLAPSE-01** — the mechanism-decomposition leg: the three
failure modes above (absence-vs-NULL collapse, grain loss, floating timestamps) isolate
the individual mechanisms behind the context-collapse claim and put a Tier-B number on
each. *(ID recorded 2026-06-10 per the benchmark-alignment audit.)*

## Results

- [results/RESULTS.md](results/RESULTS.md) and [results/results.json](results/results.json): the entry point (regenerated by `run.py`).
- [results/param_sweep.json](results/param_sweep.json): the 2026-06-14 sweep of the two corpus parameters.

## Versions and pins

No `requirements.txt` in this folder; the README's reproduce step installs the root `requirements.txt`
(`duckdb==1.5.3`, which `results/results.json` records).

## Evidence tier and limits

Tier B, synthetic, single host, as set out under "Honesty boundary" above, which also names the two
magnitudes that are corpus parameters (grain F1 tracks the decoy-to-beacon ratio, floating-time recall
tracks the cross-zone fraction) and the absence-to-NULL miss that is 100% by construction.

## Corrections

- *(corrected 2026-11-17: the headline table carries a column saying each lossy number follows from
  construction, and the absence row names the naive query.)*
