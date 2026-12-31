---
type: benchmark-spec
title: "R3 amendment 2026-12-30: freeze of the local Option G arm (gemma4:26b, compacted)"
created: 2026-12-30
amends: R3.md, R3-AMENDMENT-2026-12-08b-rulings.md item 3, R3-local-arms-amendment-DRAFT.md
status: frozen-owner-chosen
tags: [pre-registration, amendment, freeze, ai-analyst, local-models, ollama, gemma4]
---

# R3 amendment 2026-12-30: local-arm freeze (Option G)

The owner accepted **Option E** (`gemma4:26b`, `1x`, `4` trials, `num_ctx: 32768`, `num_thread: 7`) on 2026-12-30,
gated on a 1-call `32k` step-12 pre-run check with automatic fallback to **Option G** (`compact_last_n: 3`,
`num_ctx: 16384`, `num_thread: 7`) if the check tripped.

The pre-run check ran on 2026-12-30 (`r3-timing/probe_32k_check.py` → `r3-timing/probe_32k_gemma4_26b.jsonl`,
recorded in `R3-local-arms-amendment-DRAFT.md` Appendix A):
- **KV cache fit:** PASS (`peak_swap_mb = 0.5 MiB`, `min_mem_avail_mb = 18,165.5 MiB`).
- **Step-12 latency ratio:** **FAIL** (`wall_s = 1,541.89 s` cold vs §2 linear fit `855.75 s` → **`1.802× > 1.500×`**).
  Breakdown: `load_s = 33.96 s`, cold `prompt_eval_s = 976.11 s` (`22.3 tok/s` on `21,804` actual tokens vs
  `11,326` estimated), `eval_s = 531.73 s` (`4.49 tok/s` on `2,388` output tokens).
- **Re-projected Option E serial hours (`4` trials + `96` no-data):** `193.2 h` (§2 fit), `~156.6 h` (warm-prefix
  adjusted), `329.5 h` (cold-measured rate, `> 300 h`).
- **Max `1x` transcript length:** Replaying all `192` `1x` Gemini trajectories at the calibrated `1.925×` factor gives
  a max of **`54,239` tokens**, which still exceeds `num_ctx: 32768`.

Per the owner's pre-registered rule, this freeze commits **Option G** (`compact_last_n: 3`, keeping system prompt,
hunt, and the last 3 turn blocks). Option G must be reported as a **labelled secondary design**, not a like-for-like
comparison against the uncompacted Gemini arm (`gemini-4-hydrogen-high` via agy `1.5.26`).

## Runtime pins

- **Ollama:** `0.40.18`
- **Model:** `gemma4:26b`, digest `001e5dafc3c7` (`18,731,025,629` B)
- **Also recorded (not run in Option G):** `gemma4:e4b`, digest `dc35e8d9c606` (`6,583,656,505` B)
- **Decoding / context:** `num_ctx: 16384`, `num_thread: 7`, `timeout: 3000`, `compact_last_n: 3`, Ollama default sampling
- **Cells & seed:** `48` cells (`12` `apt29-real` + `12` `testbed` at `1x`, each `evidence` + `no_data`), `4` trials = **`192` episodes**, seed `20261230`
- **Launch command (when owner authorizes run):**
  `nohup python3 r3_harness/run_r3.py --backend ollama --manifest r3_freeze_candidate/run_manifest_local.json --out r3_run_local > r3_run_local/nohup.out 2>&1 &`

## Frozen hashes (sha256)

```text
ca2922de48cc3ed575cc44bf9138a73a1c4fb2b746ed5daf2823de16c32af917  R3-local-arms-amendment-DRAFT.md
dc7168b016d0329551f6b7d0360ad734a2da78e4b91d18c2e8d619c69ac103a6  r3_freeze_candidate/run_manifest_local.json
27433fc10819c8188394393c282b0e995688077f4e7132cb3cd39f8b517065a4  r3_harness/harness.py
a0cba8ceb5ca34254721b3141d2a97b4eac071953aa2ba000087fe9633e59bc3  r3_harness/run_r3.py
0fd7692ccadffa23b4628986aa910ac8b8d1264cad0290a77664c2d99b2804b8  r3_freeze_candidate/hunts.json
6905b9504b7e9be14e8d6e3725fe15d6f3aa879dac20e172277b54bd24e3635c  r3_freeze_candidate/gold.json
1ae58df6e7e38655300e0092cbacfce88fd1abbf4809a60462e0fde9992b0c2c  r3-timing/probe_32k_check.py
5e17f2cc82204088b4b5334877ab9a21140d5d4e05a895c08a68b07b6585868a  r3-timing/probe_32k_gemma4_26b.jsonl
```

## Verification performed

- `py_compile` clean on `r3_harness/{harness,run_r3}.py`.
- `--order-only` on `run_manifest_local.json` printed `192` lines.
- `--stub` dry-run on `run_manifest_local.json` (`--max-episodes 4`) exited `0`, produced 4 valid JSON episode files.
- `--stub` backwards-compatibility check on `run_manifest.json` (`--max-episodes 2`) exited `0` with original `agy` pin checks intact.
