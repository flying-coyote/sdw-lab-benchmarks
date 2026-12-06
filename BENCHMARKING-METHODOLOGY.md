---
type: benchmark-spec
title: "Lab Benchmarking Methodology — Cross-Cutting Standard"
created: 2026-06-05
tags: [methodology, benchmarking, config-parity, coefficient-of-variation, parquet, wsl2]
---

# Lab benchmarking methodology

A cross-cutting standard for every benchmark in this repo. It exists because of a concrete miss: the
BENCH-E large-scan arm compared Apache Iceberg against DuckLake and found DuckLake read faster while
using more storage, until a diagnostic (`ocsf-read-scan/config_probe.py`) showed the two write paths
used **different Parquet codecs and row-group sizes by default** (Iceberg via pyiceberg = ZSTD, 1M-row
groups; DuckLake via DuckDB = Snappy, 122,880-row groups), so the "format comparison" was confounded by
compression and layout. This document is the rule set that prevents that class of error, drawn from the
benchmarks that take methodology seriously (ClickBench, db-benchmarks.com and benchANT) and scoped
honestly to what a single WSL2 host can and cannot enforce. A second miss, in November 2026, added the
rule that comes before all the others, that a published result has to be capable of failing (§11), and
the pre-registration protocol that goes with it (§12).

## Decision: the standard we commit to

One standard, stuck to: the **db-benchmarks rigor principles** (configuration parity, cold/hot,
coefficient of variation, isolation) as the north star, with **ClickBench's reporting model** (cold +
hot-min, default-config baseline, within-class relative ratios) for how results are presented. Adapted
to a single embedded-engine host, this is fully achievable here — verified, not assumed.

**Environment (decided): the Beelink under WSL2 with the Windows "High Performance" power plan.** We
characterized the host (`env_characterize.py`) under both plans. On the default "AMD Ryzen Balanced"
plan, sustained queries ran at CV 2.9–5.8% and short (~26ms) queries at CV 19.8% — the on-demand
governor's ramp lag. Switching the Windows power plan to High Performance dropped in-memory-heavy CV
from **5.8% → 0.8%**, the short-query CV from **19.8% → 2.7%**, with every query class GREEN (<5%) and
no thermal drift. So the CPU-frequency variance that would otherwise justify a native-Linux boot is
resolved by a Windows-side power-plan setting; **we run benches on High Performance and do not need to
leave WSL2.** Re-run `env_characterize.py` if the host or plan changes; if a future workload shows CV
above its claimed delta there, escalate (native Linux boot, or a cloud fixed-frequency instance).
*(Noted 2026-11-17: `env_characterize.py` prints its CV table and does not write a results file, and no
file in the tree records the run behind the 5.8% → 0.8% and 19.8% → 2.7% figures, so those numbers
cannot be re-derived from the repo; a re-run that saves its output would close that.)*

## Confidentiality: what never lands in this repo

This repo is public, and a private, NDA-gated catalog benchmark exists alongside it, so the line between
them is written here rather than left to memory (rule adopted 2026-11-08). Three classes are never committed to this repo, in a results file, a README, a commit message, a
fixture or a code comment:
- **Client names**, and any detail specific enough to identify a client engagement (environment sizes,
  vendor stacks, incident dates). Anonymize to a role or sector, or leave it out.
- **NDA-sourced numbers**: any figure obtained under a non-disclosure agreement, a vendor evaluation
  licence or a private briefing, even when the number looks generic.
- **Content from the private catalog benchmark**: its workloads, results,
  configurations, vendor names in that context, and anything derived from them.

There is no scanner for this, by decision. The control is the author checking each of the three classes
before a commit, and a reviewer checking again before a push. When it is unclear whether something falls
in a class, it stays out until Jeremy rules. The DeWitt-clause restriction (no public results for an
engine whose licence forbids them) is a separate rule and binds as well.

## Principles

### 1. Configuration parity (the rule the confound taught us) — ENFORCED
When the benchmark's claim is about system/format A vs B, every knob that is *not* the variable under
test must be held equal and **verified**, not assumed. For a Parquet-backed comparison that means:
compression codec, compression level, row-group size (in **both** rows and bytes), page size, Parquet
version (V1/V2), target file size, and sort order. Write the comparison both ways and read the actual
file footers (`pyarrow.parquet` metadata or DuckDB `parquet_metadata()`) to confirm the knob took before
trusting any latency. The residual difference after parity is the real system effect; the difference
before parity is mostly encoding. Report a **default-config** comparison and a **parity-normalized**
comparison as two distinct results — never let a default mismatch masquerade as an architecture finding.

### 2. Same hardware, same engine, same data — ENFORCED
One physical host, one read engine across all arms (so the variable is the system, not the client), and
a seeded corpus that is byte-identical across arms. Corpus identity is fingerprinted; results are scored
twice and asserted identical on **logical content** (not file bytes — see `ocsf-parquet-determinism`).

### 3. Cold and hot, reported separately — PARTIAL (cold needs privilege)
Analytical scans are often cold in production, so a hot-only number overstates. ClickBench's model:
**cold** = clear OS page cache + restart the engine process before the query; **hot** = the fastest of
N warm runs. We adopt the cold/hot split and report both. Caveat on this host: clearing the OS page
cache requires `echo 3 > /proc/sys/vm/drop_caches` as root; the harness runs unprivileged, so a true
cold run needs a privileged pre-step (a `sudo` drop-caches, or a NOPASSWD rule). Where that isn't
available, runs are labelled **hot/warm only** rather than pretending to be cold.

### 4. Stability before claims — coefficient of variation — ENFORCED
Per db-benchmarks: do not claim "A is N% faster than B" if the run-to-run coefficient of variation is
itself ≳ N%. Every latency is reported as a **median over ≥3 trials with its CV**; a format/system
delta is only called real when it exceeds the CV. This replaces single-run medians, and it is also our
honest substitute for the CPU-frequency pin we cannot set (see §7).

### 5. Isolation — ENFORCED by discipline
Nothing else heavy runs during a timing pass (this is also the OOM-serialization rule from the resource
config). Heavy benches are run one at a time; concurrent runs invalidate the timing.

### 6. Defaults vs tuning, declared — ENFORCED
Default-configuration results are the baseline (ClickBench's stance). Any tuning is a separate, labelled
result with the knobs documented. The DuckLake/Iceberg default-codec mismatch is precisely why both a
default and a parity result are required for any format comparison.

### 7. CPU frequency — SOLVED via the Windows power plan (not a WSL caveat after all)
A WSL2 guest can't set the governor, but the Windows host can, and that is sufficient: the High
Performance power plan holds the cores near max and removes the on-demand downclock that was the noise
source (§Decision: CV 5.8%→0.8% on sustained, 19.8%→2.7% on short queries). So run benches on High
Performance and confirm with `env_characterize.py`; CV reporting (§4) catches any residual variance.

### 7a. Guest clock rate: chrony since 2026-11-07 (dated note)
On the Beelink (Ryzen 7 5800H, WSL2), the guest clock ran about 4% slow against Windows until chrony
replaced systemd-timesyncd on 2026-11-07. Timesyncd was correcting the drift by stepping the realtime
clock forward roughly 1.2 s every 32 s, and containers under Docker Desktop share the WSL2 kernel, so
they inherited the same slow clock and the same steps. Three consequences for results produced on this
host before that date:
- Absolute durations read about 4% short.
- Ratios between arms measured in the same run are unaffected, because every arm saw the same clock.
  (Corrected 2026-11-16: this holds only where both arms' timing ran on the same kind of clock. In the
  stream-complexity real-clock trials the batch lander's ~58 s `time.sleep` ran on the monotonic clock while
  the latency baseline used the wall clock, so batch's 1x medians carry the drift and the stream arm's don't:
  v2's ~2.3 s lander lag (`RESULTS-v2-2026-11-03.md` l.123, about 58 s x 4%) and v3's negative batch median
  (`RESULTS-v3-risingwave-2026-11-07.md` l.110). Counts and the 20x medians are unaffected.)
- Comparisons between event time and wall-clock time may contain steps. The stream-complexity RisingWave
  v3 results (`stream-complexity/results/RESULTS-v3-risingwave-2026-11-07.md`) already carry this caveat.

The in-container picture did not match the host one exactly: the v3 run logged the container wall clock
stepping backwards about 2.6 s every 27 to 30 s, with a larger gap between monotonic and wall time than
the host's 4%. The two have not been reconciled, and the likeliest reading is that more than one time
correction was acting on the shared kernel. After chrony, a 40 s check inside a container showed
`/proc/uptime` and `date` advancing together (40 s each, at one-second resolution), and the host matched
Windows to within a millisecond over 40 s, so treat the pre-2026-11-07 numbers as carrying a clock error
of unknown sign in the container case, not a clean 4%.

Pre-run check from now on: `chronyc tracking` should report a small `System time` offset (milliseconds or
less, not seconds) before a timed run starts. If chrony is not running, or the offset is large, fix the
clock first and treat any absolute timing from that run as suspect.

### 7b. Rig stamp on latency-bearing RESULTS files — ADOPTED 2026-11-08; back-stamp done 2026-12-06 in two passes, pre-chrony files then post-chrony files
Every RESULTS file that reports an absolute duration (latency, throughput, wall time, load time) carries a
rig stamp near the top: host (for example the Beelink, Ryzen 7 5800H, WSL2), Windows power plan, the date
of the run, engine versions, and the clock state at the time, meaning either "chrony, `chronyc tracking`
offset checked" or "pre-2026-11-07, timesyncd: absolute durations read about 4% short, container clock
error of unknown sign (§7a)". Results that report only correctness, answer equality, sizes, counts or
within-run ratios do not need one. The stamp exists because the §7a clock error is invisible in a number
once it leaves the run, and a stamp is the only way a reader can tell a pre-chrony timing from a corrected
one (rule adopted 2026-11-08). Back-stamping applies to the existing latency-bearing
RESULTS files, with `ocsf-read-scan/` and the other pre-chrony timings done in the same pass; until a file
is stamped, treat its absolute durations under §7a.

*(Second back-stamp pass 2026-12-06: the 14 files from runs after the chrony fix (2026-11-09 to 2026-11-16) now carry a stamp too, so 41 of the 45 files listed in [`docs/AUDIT-2026-11-17-open-items.md`](docs/AUDIT-2026-11-17-open-items.md) are stamped and the other four are the ones named below that report no measured duration and need none. Each of the 14 stamps was written from that run's own record and not from a sibling run's, and where the record is silent the stamp says `not recorded`: eight of the 14 runs logged a `chronyc tracking` reading and six did not, and no run observed the Windows power plan, since 13 say nothing about it and `t5-model-artifact-scanning/results/rig.txt` records it as assumed from this methodology and not re-verified from inside WSL. Five of the eight logged readings reach between 0.6088 s and 1.41 s slow, which is above the milliseconds target of §7a, though each of those runs either timed its durations on a monotonic clock or reports no timings, so the offset does not enter the figures; the one exception I found among the files that report timings is `iceberg-compaction/RESULTS-MANIFEST-ARM-2026-11-16.md`, whose table-build and rewrite wall times use `time.time()` and have no clock reading beside them. Five of the 14 files say they report no timings or hold only an incidental duration, and they were stamped anyway so that the list closes; their stamps say so. No measured number was changed.)* *(Back-stamp pass 2026-12-06, triage R8: 27 of the 45 files listed below, plus the 8 `ocsf-read-scan/results/*.md` files, now carry a clock-only stamp at the top that names the pre-2026-11-07 timesyncd state of §7a. The 27 are the files dated before the chrony fix, and the other 18 are four that turned out not to report a measured duration plus the 14 from later runs. Those four are `ocsf-sigma-detection` (three files, whose only unit-bearing numbers are rule windows and a planted-event gap) and `deterministic-routing-sim` (latencies quoted from other benches). The stamp names only the clock state and the host; Windows power plan and engine versions are left to each file or folder, so a file whose run record lacks them is clock-stamped and not fully stamped. The 14 files from runs after the fix (2026-11-09 to 2026-11-16) were left unstamped in this first pass, because five of them mention the clock and the rest do not, none was checked against its run logs, and I did not want to assert a clock state I had not seen (the second pass above read the logs and stamped them); the list is in [`docs/AUDIT-2026-11-17-open-items.md`](docs/AUDIT-2026-11-17-open-items.md). No measured number was changed.)* *(Counted 2026-11-17: back-stamping had not happened yet. Of the 127 `RESULTS*.md` files outside the
frozen `ontology-vs-schema-gate/` and the five copies kept under `verification/` or `verify/` subfolders,
58 report at least one absolute duration or rate with a unit (ms, seconds, minutes, rows/s and the like),
13 of those carry a rig stamp or record both the clock state and the power plan, and 45 carry neither.
The count is a pattern match over the files, so it can miss a duration written without a unit and can
count a file whose only duration is incidental. The 45 files are listed, and the pattern described in words, in
[`docs/AUDIT-2026-11-17-open-items.md`](docs/AUDIT-2026-11-17-open-items.md), and the per-bench audit adds
the stamp where the run record allows it.)* *(Noted 2026-11-22: the script that produced this count is
not in the repository, and a pattern match described only in words can be reimplemented with different
results, so the count cannot be reproduced exactly from this repository until a counting script is
committed. Fourteen of the 45
files were first committed after the rule was adopted on 2026-11-08, so the gap is not only in older
files.)*

### 8. What remains genuinely ACKNOWLEDGED, not faked
- **Non-invasive measurement** (benchANT: don't run the harness on the system under test). DuckDB is an
  embedded engine, so timing is necessarily in-process; we keep harness work out of the timed region and
  accept in-process measurement as inherent to embedded-engine benchmarking.
- **Cold runs** need a root OS-cache purge (`echo 3 > /proc/sys/vm/drop_caches`); unprivileged runs are
  labelled hot/warm only rather than pretending to be cold.

### 9. Pin the artifact, sweep the scale (the chDB lesson) — ENFORCED for correctness findings
The chDB Bloom-pushdown undercount made both halves of this concrete, after a near-miss in each direction.
- **Pin the artifact, not the generator.** Parquet from a parallel writer is not byte-reproducible (the
  row-group composition shuffles run to run — see `ocsf-parquet-determinism/`), so "regenerate with the
  generator + pinned versions" does *not* pin a finding that depends on the file's layout. A
  reproducibility-critical result records `lib.common.pin_artifact()`: a layout-independent **logical
  fingerprint** (hash the rows, not the bytes), the **structural manifest** (row count, row-group count,
  per-column encodings, bloom-filter presence — i.e. the finding's *preconditions*, made explicit instead of
  left implicit in "the generator"), and the byte hash (exact, when the write was forced deterministic).
- **Sweep the scale; don't trust one "cheap" point.** The undercount reproduced at 100M rows / ~8k row groups
  and *not* at 10M / ~800 — a smaller scale chosen to make the bug cheap to study reported clean. Correctness
  findings run through `lib.common.scale_sweep()` across at least two scales, and the isolation scale is
  validated against the scale the bug was first seen at rather than assumed to shrink. Worked example:
  `clickhouse-vs-duckdb/scale_pin_repro.py`.

### 10. LLM arms: stability, contamination, harness, strata — ENFORCED for any bench with a generation step
Added 2026-11-07 from production evaluation practice reported at [un]prompted II (October 2026). The
engine principles above assume a deterministic system under test; an LLM arm is not one, and four
failure modes follow from that which CV over latency does not catch.
- **Verdict stability (run-to-run flip rate).** Report, per (arm, query, model), the share of repeated
  trials whose scored verdict differs from the modal verdict, beside the per-trial mean. Wiz re-ran its
  production SOC agent on identical threats and found "on around 6% of the time, the verdict flips";
  a shadow model with "98% of verdict agreement" on ~11,000 production threats still "generated 44% more
  false alarms", and one threat "investigated 33 times in the same day" was wrong in 32 of the 33 at high
  self-reported confidence, so self-reported confidence is not a substitute measure (Waitzenberg/Harush,
  "Same Threat, Two Verdicts"; vendor describing its own agent, Tier B for method, C for efficacy). BENCH-C v2 and
  v2.1 already collect 8 trials per cell, so the flip rate is derivable from data on disk; the frozen
  pre-registrations are not amended, and the metric applies to new runs. Agreement between two arms or
  two models is reported as agreement, never as accuracy.
- **Contamination exposure, and a no-data arm where the corpus is public.** Public security datasets are
  memorized: run the same questions with the evidence withheld and report that score as the floor. Louie.ai
  ran the BOTSv3 CTF "with Splunk disabled" and scored "Opus 5.5 29% Opus 4.6 17% Sonnet 4.6 10%"
  (Meyerovich, "Three Years of Evals Later", deck; vendor, Tier C), and Kovalsky/Arshad got "207 right again"
  after withdrawing the documentation the agent had read ("Your AI Analyst Is Confidently Wrong"; Tier B). The mapping oracle's
  `none` condition is this lab's existing precedent and generalizes. Deterministic arms with no model in
  the loop (pySigma-compiled rules, curated SQL) are exempt and say so in their README.
- **Harness, prompt format and tuning disclosed; a tuned lift is re-run on a second model before it is
  claimed.** Prompt and skill optimizations overfit: Dan Dye saw operational loss drop 99% after
  evolving his skills, and "when I test those changes in a different model, or a different harness, the
  improvements disappear"; rubrics embedded in the skills were "basically giving the LLM the answer to the
  test" ("Engineering Context for SOC Agents"; Tier B). Scoring rubrics and gold answers never enter a prompt, skill or
  grounding note. `RESULTS-headtohead-2026-06-16.md` already notes that no prompt ablation was run; this
  names the rule.
- **Per-stratum reporting, never pooled.** Report every dataset, source and query class separately before
  any pooled number. Intuit's activation-probe guardrail held 98.1% recall on 11,086 held-out attack
  prompts and 85.4% on a disjoint 996-prompt red-team set, and "one backbone missed 140 of 140 injections
  rendered as text inside an unfamiliar image layout", which a pooled score hid (Shtar/Elad,
  "Reading the Residual Stream", deck; Tier B). BENCH-A's routine/adversary-tail split is the existing instance.
- **Seeded gold subset as a cheap oracle.** Where a full answer key is too costly, a hand-verified subset
  of about 100 items dispersed inside the larger task can stand in for whole-run precision and recall;
  Kovalsky/Arshad report it "turned out to be a pretty good proxy for overall model performance" across a
  4,000-plus question run, and that recall collapse, not hallucination, dominated as evidence volume grew
  ("Hallucination is a tiny, tiny percentage of the overall problem"; Tier B, one team's
  experience). Score false negatives as a first-class outcome, not only invented answers.
- **Synthetic-data recognition.** Frontier models can tell simulator output from real attacks: Torq
  reports that with Caldera or Kali environments "frontiers tell that they're synthetic data and not real
  attacks very early on", and that well-known public SOC datasets are saturated (Cohen/Herzog,
  "When Humans Can't Make It Hard Enough"; vendor, Tier C). A synthetic corpus fed to an LLM arm declares this as a validity
  limit, and a run can probe it by asking the model directly whether the evidence looks synthetic.

Every quote above was re-checked on 2026-11-07 against the talk transcripts and decks, which are held
locally rather than in this repo.

### 11. A result must be able to fail (adopted 2026-11-17)
Before any headline number is published, ask what outcome would have counted as failure and whether the
harness could have produced it. The rule exists because of a published result that could not fail. The
OCSF-to-D3FEND gate reported catching 231 of 231 injected mapping errors, and reading the code for the
pre-registration of `ontology-vs-schema-gate/` (its `PREREGISTRATION.md`, section 2, item 3) showed that
each corrupted class was asserted as a subclass of two artifacts the same file had declared disjoint, so
the reasoner was bound to flag every one of them whatever the mapping had been; the figure confirmed that
the reasoner ran and said nothing about its power to catch a real mistake, and the same section records
that the corpus run never loaded D3FEND itself. Every headline number now answers five questions, and the
bench README carries the answers.

1. **What outcome would have counted as failure, and can the harness produce it?** If the scored quantity
   is fixed by how the inputs were generated (a rule matching a value the generator planted, an error
   asserted into classes the same file declares disjoint, a router scored against the table its rules were
   written from), the result is a demonstration of a mechanism and is labelled as one, never as a rate.
2. **Is there a baseline or negative control**, and is it one a competent practitioner would accept rather
   than a strawman?
3. **Are injected or planted positives the only positives?** If so, the result is reported as "N of N
   injected cases flagged", and the words recall, catch rate and detects are not used without that
   qualifier. A rate on natural positives (real errors in a real corpus, real attacks in public telemetry)
   is reported separately and never pooled with the injected count.
4. **Do the README, the RESULTS file and the results JSON agree**, with each other and with any later
   re-score or post-hoc file in the folder?
5. **Are the versions pinned, and are the pins the ones the result ran on?**

The answer goes into the bench's `bench.yaml` as `claim_kind` (`measured`, `demonstration`, `mixed`, or
`none` where nothing is scored yet),
which the top-level index shows beside the status. A demonstration is still worth publishing, since an
end-to-end mechanism that runs is useful evidence, as long as nobody reading it can mistake it for a rate.

### 12. Pre-registration protocol (adopted 2026-11-17, from the November benches)
A bench that tests a hypothesis with a threshold freezes its design before the first scored run, and the
November benches settled on a protocol that this principle makes the default:
- **Hash file.** A `.sha256` file beside the design lists the sha256 of the pre-registration and of every
  input, rule or harness file whose content the verdict depends on, in `hash, two spaces, path` form, with
  paths relative to the bench folder so a reader can verify it from a fresh clone. Where an amendment was
  appended into the hashed file, verify the body by hashing the lines above the amendment heading (for
  example `head -n 201 t3-guardrail-adaptive/PREREGISTRATION.md | sha256sum`, which matches the recorded
  hash where `sha256sum -c` on the whole file fails; noted 2026-11-22).
- **Frozen-at stamp.** The design records when it was frozen (a `frozen-at` line or a `prereg.frozen-at`
  file), and a `clock-pre-run.txt` or equivalent records the start of the first scored run, so the order
  is checkable from the in-file stamps. Where the design and its first results were committed together,
  version-control history cannot show the order (true of 15 of the 20 November folders with a
  `PREREGISTRATION.md`), so new benches commit the frozen design before the scored run (reworded
  2026-11-22).
- **Who froze it.** The design names who froze it, and says so plainly when it was frozen by an agent and
  not reviewed by the owner, because that affects how much weight the pre-registration carries.
- **Amendments below the hashed body.** A later change is appended under a dated heading below the
  original text, never edited into the hashed body, so the hash of the original body still verifies; RESULTS declares
  every deviation from the frozen design and checks each verdict against the frozen threshold.
- **Never after the fact.** A bench without a pre-registration says "Pre-registration: none" in its README,
  and no design is written or back-dated after the run it would govern.

## Reporting checklist (every comparative bench)
- [ ] Per query: cold (if privileged) and hot-min, plus **median + CV over ≥3 trials**.
- [ ] On-disk size, file count, row-group count, **and the footer-verified codec/row-group** per arm.
- [ ] Load/write time, separately from read latency.
- [ ] Guest clock checked before the run (`chronyc tracking`, small `System time` offset; §7a).
- [ ] Rig stamp at the top of any RESULTS file that reports an absolute duration (§7b).
- [ ] Nothing from the three never-commit classes (client names, NDA-sourced numbers, private catalog-benchmark content).
- [ ] The headline passes the five questions of §11, and `claim_kind` in `bench.yaml` says whether it is measured, a demonstration, mixed, or `none` (nothing scored yet).
- [ ] If the bench has a pre-registration, its hash verifies, its freeze precedes the first scored run on in-file evidence, and every deviation is declared (§12).
- [ ] Relative ratios within a single hardware+tuning class (cross-class comparison is invalid).
- [ ] Tier label, single-machine caveat, and the explicit list of what was held constant vs varied.
- [ ] Logical answer-equality across arms.
- [ ] For a correctness finding: the **pinned artifact** (logical fingerprint + manifest) and the **scales swept**.
- [ ] For an LLM arm (§10): **verdict flip rate** over repeated trials beside the mean; **contamination exposure
  declared**, with a **no-data arm** run where the corpus is public (or the deterministic-arm exemption stated);
  **harness, prompt format and any tuning disclosed**, with a tuned lift re-run on a second model; results
  **per stratum** before any pooled figure; synthetic-corpus recognition named as a limit.

## Sources
- ClickBench — github.com/ClickHouse/ClickBench (run protocol, scoring weights, self-acknowledged biases)
- db-benchmarks — github.com/db-benchmarks/db-benchmarks (cache purge, restart-per-query, CV, CPU pin, NVMe)
- benchANT — benchant.com/blog/database-benchmarking (non-invasive measurement, statistical rigor)
- ClickHouse benchmark dashboard — benchmark.clickhouse.com (within-class relative normalization)
- [un]prompted II, October 2026 (transcripts and decks held locally, not in this repo): Tal Waitzenberg and
  Erez Harush (Wiz), "Same Threat, Two Verdicts: Shadow Testing Our SOC Agent"; Leo Meyerovich (Louie.ai),
  "Three Years of Evals Later: What's Changing in Model and Harness IR/SOC Scores"; Maxim Kovalsky and Ali
  Arshad, "Your AI Analyst Is Confidently Wrong: Adversarial QC for Agentic Security Analysis"; Dan Dye,
  "Engineering Context for SOC Agents: Lessons, Failures and Open Questions"; Shtar/Elad (Intuit),
  "Reading the Residual Stream: Productizing Activation-Probe Security at Intuit"; Noam Cohen and Jeremy
  Herzog (Torq), "When Humans Can't Make It Hard Enough: Self-Hardening Environments for Frontier AI
  Investigators". Practitioner talks, Tier B for method; vendor efficacy figures Tier C.
