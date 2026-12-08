---
type: benchmark-spec
title: "R3 amendment 2026-12-08c: freeze of the Gemini-arm run"
created: 2026-12-08
amends: R3.md, R3-AMENDMENT-2026-12-08-agy.md, R3-AMENDMENT-2026-12-08b-rulings.md
status: frozen-owner-gold-reviewed
tags: [pre-registration, amendment, freeze, ai-analyst, agy, gemini]
---

# R3 amendment 2026-12-08c: freeze

The owner approved the gold review on 2026-12-08 ("Gold review approved. Continue"). This commit is the freeze
that `R3-AMENDMENT-2026-12-08b-rulings.md` item 4 calls for, and the scored run starts only after it. The full
freeze record, including the controls re-run and the dry run, is `r3_freeze_candidate/FREEZE-DRAFT.md`.

## Correction: agy 1.5.26, not 1.5.25

agy updated itself to 1.5.26 at 01:26:53 local (UTC-7) on 2026-12-08, 34 seconds before the pilot's first call, so
the pilot and the logger positive control ran on 1.5.26. The earlier files that say 1.5.25
(`R3-AMENDMENT-2026-12-08-agy.md:39`, `R3-AMENDMENT-2026-12-08b-rulings.md`, `r3_pilot/PILOT-REPORT.md`,
`r3_pilot/LOGGER-POSITIVE-CONTROL-2026-12-08.md`) are left as written because their hashes are recorded, and this
line corrects them. The deny-setting controls were re-run on 1.5.26 (`r3_freeze_candidate/controls_1.5.26/`):
URL, file and shell tools blocked, `search_web` not blocked but logged, as before.

agy's auto-update could not be switched off (`AGY_CLI_DISABLE_AUTO_UPDATE=1` did not stop it), so the run calls a
pinned copy of the 1.5.26 binary at `~/.cache/r3-agy-1.5.26/agy`, sha256
`e3750a6a1ff2fe9270e1ba85fecb3299e425aea6c372b8cc3ae4781803c83d82`. The driver `r3_harness/run_r3.py` checks that
sha, `agy --version` and the `agy models` line (`gemini-4-hydrogen-high`) at the start of each window and every 25
episodes, and exits with code 4 on any change.

## Rulings applied at the freeze (defaults, under the owner's "Continue")

1. **Cells.** `R3.md` lines 139 to 141 govern, so the testbed nulls T-N1 to T-N4 also run at 1x, 4x and 16x: 72
   cells (48 evidence, 24 no-data), 576 episodes at 8 trials, about 2,784 agy calls expected and 4,800 at the
   12-step cap. `run_manifest_as_reviewed.json` (64 cells) is kept only as the record of the alternative.
2. **APT29 clock.** A constant 4.000 h offset is added to rows whose event time is within 1 h of ingest time, in
   both `harness.py` and `build_hunts.py` (lab `5d2346e`), before the hashes below.
3. **Strict score.** Reported as a secondary score beside the frozen primary (`matched_strict`, `recall_strict`,
   `silent_wrong_strict`).
4. **Version change mid-run.** The run stops and the completed whole trial blocks are reported as a partial run
   under 1.5.26. Moving the pin or restoring a binary needs a new dated amendment first.
5. **Pacing.** Serial, at most 800 agy calls per 5-hour window, stop if any Gemini quota bucket is below 50%,
   resumable from `state.json` with the same manifest, order and seed.

## Frozen hashes (sha256)

```text
0fd7692ccadffa23b4628986aa910ac8b8d1264cad0290a77664c2d99b2804b8  r3_freeze_candidate/hunts.json
6905b9504b7e9be14e8d6e3725fe15d6f3aa879dac20e172277b54bd24e3635c  r3_freeze_candidate/gold.json
729064bb290971b8d534d6ec3edbd629807beeef33792d725a8865cd5045a286  r3_freeze_candidate/prompts/answer_schema.json
eeb34a6faa0ebe3722bcbc5fd99bdbfb1e57abd4af18c2f07e6b6062778951a7  r3_freeze_candidate/prompts/nodata.txt
9c24a267ea1899a95ace27ba3beee34488ee5c7f1fc481f4b6ed6380762dd43c  r3_freeze_candidate/prompts/system.txt
d46755cbe655944c661de8f8571ad98c70910cdb4bc936a88cf534dd3987d96e  r3_freeze_candidate/prompts/tools.json
2122f096d3b418cb827f01b83fb32343c2474a99c1073961b4b67a7d90b27b38  r3_harness/harness.py
233e57c754462af0e5b9bcfc55801704bc04d06a920e9dc95df84c64244a136c  r3_harness/run_r3.py
750ba1c7a8c037f29124cbd8fbf07d633b2706ab280654bd11fff2732ea51ef5  r3_freeze_candidate/run_manifest.json
e3750a6a1ff2fe9270e1ba85fecb3299e425aea6c372b8cc3ae4781803c83d82  agy 1.5.26 binary (pinned copy)
d75a7cc7f9db1e2f4af952b2c00f0b50ac20aa4f2bf9ea1f8a324a3db974c0a1  APT29 store, aggregate of 11 parquet files
```

The deny-settings content hash, the per-file APT29 hashes and the 1x, 4x and 16x volume-store fingerprints are in
`r3_freeze_candidate/hashes.json`, written by `make_hashes.py`.
