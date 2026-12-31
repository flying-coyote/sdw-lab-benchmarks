# R3 dropped-field arms

Does an AI analyst lose findings, and does it notice, when the pipeline has dropped or coarsened fields? These
arms rerun R3's testbed hunts on bench-a's Store N and add a field-retention task. The design and hypotheses are in
[../R3-AMENDMENT-2026-12-21-dropped-fields-DRAFT.md](../R3-AMENDMENT-2026-12-21-dropped-fields-DRAFT.md).
Status: Gemini runs (N1, N2, field retention) finished and scored 2026-12-22; results in ../RESULTS.md. Harness updated 2026-12-31 (blind field-retention default, byte-budget enforcement, `_NO_GAP` sentinel filter, hidden Store N notes default tagged `-nonotes`); `FREEZE-2026-12-21.sha256` kept intact for the Dec 21–22 run.

| file | what it does |
| --- | --- |
| `store_n.py` | builds Store N from an R3 volume level's raw corpus and exposes it under R3's table names |
| `recoverability.py` | marks each gold item recoverable or not on Store F and Store N; authored blockers per hunt |
| `run_dropped_fields.py` | arms N1 (frozen prompts, Store N) and N2 (gap prompt, both stores); agy, ollama or stub |
| `score_dropped_fields.py` | N1 recall F minus N with a bootstrap over hunts; N2 gap-awareness rates |
| `field_retention.py` | task 3: cost-first, random, oracle and model drop lists under 25, 50 and 75% byte budgets |
| `prompts/` | gap addendum, gap answer schema, field-retention prompts |

## Run order

```bash
cd ai-analyst-preregs
python3 r3_freeze_candidate/make_volume.py 1          # only if _work/vol1x is missing
cd r3_dropped_fields
python3 store_n.py 1
python3 recoverability.py --level 1
python3 field_retention.py --level 1                  # baselines, no model
python3 run_dropped_fields.py --arm N1 --backend stub --trials 1 --out runs_stub
python3 field_retention.py --level 1 --call agy --model gemini-4-hydrogen-high --trials 4
python3 run_dropped_fields.py --arm N1 --backend agy --model gemini-4-hydrogen-high --trials 8
python3 run_dropped_fields.py --arm N2 --backend agy --model gemini-4-hydrogen-high --trials 4
python3 score_dropped_fields.py --level 1
```

Expected run time on the hub, from R3's pace (576 episodes over about 38 hours with quota stops): N1 and N2 are 96
episodes each, so roughly 6 hours apiece; the field-retention model arm is 12 single calls.

Pins: `../requirements.txt` (duckdb). The first pass here used duckdb 1.5.4. The agy runs use the pinned binary at `R3_AGY_BIN`, as R3 did.
