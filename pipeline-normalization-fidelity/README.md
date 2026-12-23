# Pipeline normalization-fidelity bench — what the OCSF mapping layer actually loses (task #10)

**Status: PRE-REGISTERED 2026-06-10, before any scored run.** This README is the
pre-registration; design, scoring, and predictions are committed ahead of the first
scored pass and will not be edited after scoring starts (errata get appended, not
rewritten). Scored runs happen in quiet machine windows only. Matrix home: Component 4
(Ingestion / Route); any scoring change goes through the lab's internal review step first.

## Why this bench

The Matrix's Component 4 criteria lead with "OCSF normalization at-source," and the
candidates' marketing all claims it, but no public benchmark measures what each tool's
shipped mapping actually preserves. The schema-crosswalk corpus (six schemas → OCSF
1.8.0) measured what the *schemas* can express; this bench measures what the *tools*
deliver — the gap between a mapping that is possible and the mapping that ships.

## Mechanism

Three pipeline tools map the same pinned multi-source corpus to OCSF 1.8.0 using each
tool's most-official available mapping (shipped function/pack first, vendor-published
example second, hand-written only where nothing official exists — and labeled as such):

- **Tenzir** (current stable at run time; built-in OCSF mapping operators)
- **Cribl** (free tier; the published OCSF pack)
- **Vector** (current stable; VRL — vendor-published OCSF examples where they exist,
  else a minimal hand-written mapping labeled non-official)

Tool and mapping-artifact versions are pinned in the results at run time; every claim
is version-bound.

**Corpus (sha256-pinned at run time, drawn from existing lab tooling):** four source
classes — Zeek conn (network), AWS CloudTrail (cloud audit), Sysmon process events
(EDR-shaped), and an authentication/identity source — at a size sized for mapping
fidelity rather than throughput (fidelity is per-record; ~100k events per source).

## Scoring (three fidelity levels, per source × tool)

1. **Field fidelity** — fraction of populated source fields that land in a typed OCSF
   attribute (vs dropped, vs stuffed into `unmapped`/raw blobs). The existing
   ocsf-mapping-fidelity gate tooling scores this level.
2. **Value fidelity** — of the fields that land, fraction whose values survive
   unmangled: type coercions, truncations, enum mistranslations, timestamp
   timezone/precision loss. Scored by deterministic value round-trip comparison.
3. **Semantic fidelity** — correct OCSF class assignment, correct activity_id /
   type_uid enums, and the five recurring crosswalk failure classes from the
   six-schema corpus checked explicitly (entity-role inversion, multi-event collapse,
   severity remapping, observables flattening, context-collapse fields).

Answer-equality discipline carried over: a panel of SOC-shaped queries (per source
class) runs against each tool's OCSF output and against a hand-verified reference
mapping; result divergence is scored as the operational cost of the fidelity loss.

## Stop rules / validity gates

- A tool scores only on sources where an official or vendor-published mapping exists;
  hand-written fills are reported separately (coverage ≠ fidelity).
- Mapping crash / refusal on a source = recorded as 0% coverage for that source, not
  excluded.
- Every fidelity number reports its denominator (populated source fields, not schema
  width).

## Predictions (pre-registered; probabilities committed before any run)

- **P1 (~70%)** Coverage ordering: Tenzir > Cribl > Vector on official-mapping
  availability across the four sources (Vector lacks shipped OCSF mappings for at
  least two).
- **P2 (~60%)** No tool exceeds 90% field fidelity on the EDR-shaped source (process
  trees and enrichment context are where mappings go to `unmapped`).
- **P3 (~65%)** Value-level damage (type coercion, timestamp precision/zone loss)
  appears in every tool on at least one source — the silent tier that field-level
  scoring misses.
- **P4 (~55%)** At least one of the five crosswalk failure classes reproduces in every
  tool's shipped mapping — i.e. the seams are OCSF's own, not tool bugs.
- **P5 (exploratory)** The query-panel divergence concentrates in hunt-shaped queries
  (group-by over enriched fields), not lookup-shaped ones — mirroring the
  detection-coarsening finding.

## Outputs

`results/RESULTS.md` (per-tool × per-source fidelity at three levels + the query-panel
divergence + P1–P5 scoring), the pinned corpus manifest, every mapping artifact used
(or its pinned upstream reference), and the reference mapping. Feeds: Matrix Component
4 ("OCSF normalization at-source" gets measured backing or measured caveats), the
what-your-data-means / six-schemas essays' tool-layer follow-up, and H-OCSF-related
hypothesis evidence (through the gate).

Single host (Beelink 5800H, WSL2 48 GB/14t), Tier B. What travels is ordering and the
failure classes; absolute percentages ride with the corpus caveat (seeded, four
sources, not your estate).

---

## Implementation note (appended 2026-06-13; pre-registration above is unchanged)

The harness is two files, plus the gold key already under `schemas/ocsf/`:

- `gen_corpus.py` — deterministic generator. Builds the four pinned source corpora
  (`_work/<source>.corpus.jsonl`, ~100k each, fixed seed off `../lib/common.py`
  `MASTER_SEED` / `BASE_EPOCH`, no wall clock) and the gold OCSF mapping per record
  (`_work/<source>.gold.jsonl`), then pins every file by sha256 in
  `_work/corpus_manifest.json`. `python gen_corpus.py --check` regenerates twice and
  asserts byte-identical (the determinism gate). The gold key is the hand-verified
  reference mapping: per source field it carries `{ocsf, status, value, note}` in the
  C1 `ocsf-mapping-fidelity` record shape — `status` is C1's typed/coerced/unmapped
  tier (the field-fidelity ceiling), `value` is the canonical OCSF value after a
  faithful coercion (the value-fidelity answer), and each record carries the OCSF
  class / `activity_id` / `type_uid` plus the five failure-class probes (the semantic
  answer). The four classes are Network Activity 4001 + Authentication 3002 (reused
  from the C1 subset) and API Activity 6003 + Process Activity 1007 (this bench's
  `schemas/ocsf/ocsf_1.8.0_ext_subset.json`).

- `score.py` — scorer. Merges the C1 subset and the ext subset, validates every gold
  OCSF target with C1's `resolve_ocsf_path` (an invented attribute fails the run),
  and scores a tool's emitted OCSF output field / value / semantic against the gold.
  `python score.py --self-check` scores the gold against a reference mapper built FROM
  the gold and asserts 100%/100%/100% — the harness's own correctness gate, no tool
  involved.

### Join contract

Each corpus row carries an explicit `_id` (a source-agnostic alias of the row's
natural id — `uid` for Zeek, `eventID` for CloudTrail, `ProcessGuid` for Sysmon,
`event_id` for auth). Each tool's mapping must carry `_id` through verbatim onto its
emitted OCSF event; `score.py` joins emitted→gold on `_id`. A source the tool
produced no output for (crash / refusal) scores 0% coverage for that source, not
excluded (README stop rule) — pass no `--emitted` for it, or an empty file.

### Where each tool's shipped mapping artifact plugs in

No pipeline tool is installed or run by this harness. For a scored run, each tool maps
`_work/<source>.corpus.jsonl` → OCSF 1.8.0 using its MOST OFFICIAL available mapping,
writes the emitted events (one per row, `_id` carried) to a JSONL file, and that file
is handed to `score.py --tool <name> --mapping-artifact "<pinned version>" --emitted
<source>=<file>`. The mapping artifact and its version are pinned into the result
(`--mapping-artifact`), so every number is version-bound.

- **Tenzir** — Tenzir's built-in OCSF mapping operators (`ocsf::*` / the `mapping`
  operators) in a TQL pipeline that reads each corpus JSONL and writes OCSF JSON.
  Plug in: the pipeline definition (`.tql`) + the Tenzir version. Tenzir ships the
  most OCSF mapping surface of the three (README P1: expect highest coverage).
- **Cribl** — Cribl Stream's published OCSF Pack (free tier). Plug in: the Pack
  version + the per-source Pipeline/Pack export that reads the corpus and emits OCSF.
  Run it through Cribl and capture the destination JSONL.
- **Vector** — VRL. Use a vendor-published OCSF VRL example where one exists for the
  source; otherwise a minimal hand-written `.vrl` labeled NON-OFFICIAL (coverage ≠
  fidelity — the hand-written fills are reported separately, README stop rule). Plug
  in: the `.vrl` transform (pin its commit/source) + the Vector version.

Per source the official-mapping availability differs (that is P1 itself), so a tool
with no official mapping for a source either gets a labeled hand-written fill or
scores that source 0% coverage — both are recorded, neither is hidden. The
`reference` tool name is reserved for the self-check (gold vs the gold-derived
reference mapper); it is the 100% control, not a fourth pipeline tool.

### Status: AUTHORED, NOT RUN

The harness (`gen_corpus.py` + `score.py` + the two OCSF subsets) is written and its
correctness gates pass, but **no scored pass against a pipeline tool has been run** —
that is Beelink-gated (single host, quiet window, per BENCHMARKING-METHODOLOGY §5
isolation), and no Tenzir / Cribl / Vector mapping has been executed. There is no
`results/` directory and no `_work/` corpus checked in (`_work/` is gitignored;
regenerate it with `gen_corpus.py`). What exists is the *instrument*, validated against
itself, not a result. The pre-registered P1–P5 in the frozen section above remain
predictions; nothing here scores them.

Two gates were run to validate the harness (neither runs a pipeline tool):

- `python gen_corpus.py --check` — regenerates each source twice and asserts
  byte-identical (the determinism gate; verified OK at n=1000).
- `python score.py --self-check` — builds the gold's own faithful mapping as an
  emitted event and scores it against the gold, asserting 100% field / 100% value /
  100% class+activity_id+type_uid AND zero failure-class reproduction per source
  (verified OK on all four sources). This is the harness-correctness gate, with no
  tool involved; a real tool's run is the only thing that produces a publishable
  number, and that has not happened.

### Errata (appended 2026-06-13; the pre-registration above is unchanged)

Authoring the scorer surfaced two harness-correctness bugs the self-check now catches,
plus one scoring choice the pre-reg left open:

1. **Field-fidelity denominator = populated fields, not schema width.** A gold field
   whose canonical value is `None` is the absence-vs-null case the gold notes already
   call out (a CloudTrail success has no `errorCode`; a successful auth has no
   `failure_reason`). Faithfully, that field is absent on that record, so it is not a
   field-fidelity obligation and is excluded from the per-record denominator — matching
   the pre-reg stop rule "every fidelity number reports its denominator (populated
   source fields, not schema width)". Without this, the gold's own faithful mapping
   scored ~93% field fidelity on CloudTrail and auth, contradicting the self-check's
   100% control. A tool that *does* emit a value where the gold is null surfaces that
   at the value level, not as a phantom field obligation.

2. **The severity-remap failure-class needed an explicit gold answer.** `severity_id`
   is derived semantics, not a 1:1 source-field mapping, so it is not in the gold
   `fields` block; the probe had no value for the faithful reference mapper to emit,
   so the severity-remap class reproduced against the gold itself (~15–19%, exactly the
   error/failure-record fraction). The gold's `severity_remap` probe now carries an
   explicit `expected_severity_id` (the faithful severity for that record), the
   reference mapper emits it, and the probe is reproduced when a tool's emitted
   `severity_id` does not match — symmetric across benign (stays Informational) and
   error/failure (lifts).

3. **ASSUMPTION FLAGGED — severity-lift magnitude.** The pre-reg names "severity
   remapping" as one of the five failure classes to check but sets **no numeric
   threshold**. The gold uses OCSF 1.8.0 `severity_id` = Informational (1) for a benign
   event and a minimal Low (2) for an error/failure. The *magnitude* of the lift (1→2)
   is an implementation choice, not a pre-registered value; the probe only needs
   "benign stays Informational, error/failure lifts above it", which any non-1 emitted
   severity on an error/failure record satisfies. If a future review wants a specific
   error→High mapping, change `_SEV_ERROR` in `gen_corpus.py` (one constant) and
   regenerate — the probe logic is value-driven and does not hard-code the magnitude.

---

## Current state and where the results are (added 2026-11-17; the pre-registration above is unchanged)

*(corrected 2026-11-17: the "Status: AUTHORED, NOT RUN" section above was true on 2026-06-13 and is now
stale. Four tool arms have run since, and `results/` exists.)*

- **Tenzir arm, 2026-06-14.** `FINDINGS-2026-06-14.md` is the write-up and `results/RESULTS.md` the
  scorer output: Zeek conn class 100%, field 80%, value 92%, `activity_id` 17%, and 0% coverage on
  CloudTrail, Sysmon and auth because no usable shipped mapping exists for them on this corpus.
- **Vector arm.** Recorded in `FINDINGS-2026-06-14.md` (Vector 0.56.0 ships no OCSF component).
- **Cribl and Logstash arms, 2026-06-16.** `cribl/RESULTS-2026-06-16.md` (the community pack on its own
  samples, not this corpus) and `logstash/RESULTS-2026-06-16.md` (neither edition ships an OCSF codec or
  filter, so both score 0%).
- **Erratum, 2026-11-15, and the corrected numbers.** The Zeek `activity_id` 17% is a gold-key artifact:
  the gold pins Traffic (6) on every record (`gen_corpus.py` l.180-181), Tenzir derives the activity from
  `conn_state`, and the two agree only on OTH, 16,702 of 100,000 records. The three "dropped" fields
  landed on other valid OCSF paths with the source value intact. Both errata, appended to
  `FINDINGS-2026-06-14.md` and `results/RESULTS.md`, state the mechanism; the corrected percentages come
  from the pre-registered re-score in `../ocsf-1.9-rescore/RESULTS.md` section (a), which puts Tenzir
  6.0.0 at field 100%, strict value 93.24%, information-preserving value 100% and accept-set activity
  83.30% under an alternates-accepting gold (confirmatory: the alternates gold was written after seeing
Tenzir's output). Read the June row through that file.

## What would have made it fail

The scorer is checked by a self-check that scores the gold's own mapping at 100% on every level, and
a tool's emitted events can land anywhere, so the scores can fail. The weak point was the gold key,
which credited only one path per field and pinned one activity value, so a faithful mapping that chose
a different valid home scored as a loss; the re-score's alternates gold is the fix.

## Pre-registration

The first half of this README is the pre-registration (2026-06-10). It is not hashed, but the
repository history shows it first committed in `fca81a1` (2026-06-10), four days before the first scored
results file (`FINDINGS-2026-06-14.md`, `27f8537`, 2026-06-14); the README was edited in later commits
(06-13 and 2026-11-17), so the frozen text is the README as committed in `fca81a1` (checked 2026-11-22). Its P1 to P5
predictions are scored in `FINDINGS-2026-06-14.md` for the arms that ran.

## Reproduce

`python gen_corpus.py --check` and `python score.py --self-check` need no tool. The Tenzir arm is
`tenzir/run_tenzir_arm.sh` (Docker, and the Community Library checked out at `671e049`), scored with
`score.py --tool tenzir --mapping-artifact ... --emitted zeek_conn=<file>`. The Logstash arm is
`logstash/run_logstash_arm.sh`. `score.py` overwrites `results/RESULTS.md` unless it is given
`--no-write` or another `--results-dir`, which would drop the erratum appended to it.

## Versions and pins

- Tenzir 6.0.0 was pulled as `tenzir/tenzir:latest` (`tenzir/run_tenzir_arm.sh` l.11 and l.38) and its
  version read with `version()`; the tag is not a digest, so a re-run of the script today pulls a
  different release. The library is pinned by commit (`671e049`).
- Vector 0.56.0 was run as `timberio/vector:latest-alpine` (`FINDINGS-2026-06-14.md` l.54), also a
  floating tag.
- Logstash images are pinned by version (`logstash-oss:7.10.2`, `logstash:8.17.0`), Cribl as
  `cribl/cribl` 4.18.1 with the community pack at v0.5.1.
- Python dependencies come from the root `requirements.txt`.

## Evidence tier and limits

Tier B: one host, a seeded synthetic corpus, four sources.

## Corrections

- 2026-11-15: errata in `FINDINGS-2026-06-14.md` and `results/RESULTS.md` (mechanism of the 17% and the
  "dropped" fields).
- 2026-11-17: this section, the stale status noted, the floating image tags listed.
- 2026-12-23: the opening status paragraph of the pre-registration now says "the lab's internal review
  step" in place of the internal review tools' names. Design, scoring and predictions are unchanged.
