---
type: benchmark-preregistration
title: "UNFROZEN DRAFT: BENCH-C isolated hybrid-retrieval re-run (2026-12-04)"
status: UNFROZEN DRAFT, agent-written, not owner-reviewed; nothing run; NOT freeze-ready as of 2026-12-06 (see "Freeze review 2026-12-06" at the end)
parent: ../ocsf-semantic-query/ (BENCH-C v2, v2.1) , unedited by this file
hypotheses: [H-CONCEPT-GRAPH-02 (owner ruling 2026-12-04, row 24 belongs to it), H-CONCEPT-GRAPH-03 (context only)]
---

# UNFROZEN DRAFT: BENCH-C isolated hybrid-retrieval re-run

Not frozen. Predictions below are fixed only when the main session commits this file with a `frozen-at` stamp and a `.sha256`; until then any number here may change, and I have not looked at any new run output (none exists). I have read the v1 and v2 results, which is why this is not blind.

## 1. What the v2 result left open

`ocsf-semantic-query/RESULTS-v2-2026-06-17.md` (Lookup section) says GraphRAG was silent-wrong at rate 1.0 on the lookup class at all three model tiers, and calls that "confounded ... not a clean test of the v2 hybrid-retrieval fix": the A9 fix enlarged the asset population (WS10 to WS28, from 2 to 12 assets), "which added retrieval noise that crowded the lookup needles out of the locked node budget". The pre-registered prediction "hybrid retrieval clears 70%" (`BENCH-C-PREREGISTRATION-v2-rerun.md:46-50`) was therefore "inconclusive here, not cleanly falsified", with a stated remedy: "an isolated re-run of the lookup class on the un-enlarged corpus". v2.1 did not do this (`RESULTS-v2.1-2026-06-17.md` covers agentic self-correct and self-consistency). Two factors changed at once between v1 and v2 for the lookup class: the retrieval strategy (vector only to vector union BM25) and the corpus (2 to 12 assets). This draft separates them.

## 2. Question

On the lookup class (A2 PowerShell command substring, A6 no-MFA event UID, A8 C2 domain, the set fixed in `run_graphrag.py` as `LOOKUP_CLASS`), does hybrid retrieval raise literal-needle recall into the retrieved context at the locked config (K_SEED 20, NODE_BUDGET 150, EDGE_BUDGET 300, HOPS 1), and does enlarging the asset population from 2 to 12 reduce it?

## 3. Arms (a 2 x 2, retrieval only, no model)

| Arm | Retrieval | Corpus | What it isolates |
|---|---|---|---|
| H0 | vector only | un-enlarged (shared `store_f`, 2 assets) | v1 baseline, replication |
| H1 | vector + BM25 union (`bm25_lite.py`, k1 1.5, b 0.75) | un-enlarged | the hybrid fix alone (the missing cell) |
| H2 | vector only | enlarged (BENCH-C-local overlay, 12 assets) | the noise effect alone |
| H3 | vector + BM25 | enlarged | v2 condition, retrieval measured directly |

Everything else is locked and identical across arms: graph builder, entity-doc text, embedding model (the one `run_graphrag.py` pins and caches by graph fingerprint, recorded in the result), seed K, ego traversal, serializer, node and edge budgets, scoring. No tuning of any budget to planted needles (v1 fairness section 6). The BM25 implementation stays the committed `bm25_lite.py`; `rank_bm25` 0.2.2 (Apache-2.0, https://pypi.org/project/rank-bm25/) is not installed in the lab and I am not adding it, because the v2 addendum made the lite fallback the documented path and swapping it here would add a third change.

Stage 2 (end to end, optional, see section 8): the same four arms with one generator model answering from the retrieved context, to connect recall to the silent/loud/correct outcome.

## 4. Metrics

Primary (deterministic, $0): literal-needle recall into the retrieved and serialized context, per query and mean over the lookup class, reported first as v1 did (`RESULTS-headtohead-2026-06-16.md` Finding 1). Each lookup query has a single needle, so per-query recall is 0 or 1 and the class mean takes values 0, 1/3, 2/3, 1; I state that now because it makes the result coarse.

Secondary, labelled exploratory because they were not in the v2 hybrid class: needle recall on A1 (60 conn uids), A5 (12 id strings) with the hybrid channel switched on for them. A1 and A5 give graded recall (0 to 1), which the three lookup queries cannot. A4 stays excluded (ill-posed, v2).

Stage 2 only: correct / silent / loud per the shared `scoring.classify`.

Also logged for every arm: rank of the needle node among seeds (or "absent"), seed count after union, nodes kept before the budget cap, and whether the needle was dropped by the budget cap versus never seeded. This separates "not retrieved" from "retrieved then crowded out", which is the exact mechanism the v2 note claims.

## 5. Predictions (fixed at freeze, written before any run)

Each is a point value with a band; a miss outside the band is reported as a miss.

| ID | Quantity | Prediction |
|---|---|---|
| P1 | H0 lookup-class mean recall | 0/3 (0.00), band 0 to 1/3. A value above 1/3 means the baseline is not the v1 behaviour and the arm is void for the isolation claim. |
| P2 | H1 lookup-class mean recall | 3/3 (1.00), band 2/3 to 1. Reason: the needles are exact substrings (`-EncodedCommand`, an event UID, a domain) that BM25 matches on token overlap and vectors miss. |
| P3 | H2 lookup-class mean recall | 0/3, band 0 to 1/3 (vector-only cannot get worse than near zero). |
| P4 | H3 lookup-class mean recall | 2/3, band 1/3 to 1. This is the substantive bet: the v2 "retrieval-under-noise" explanation predicts H3 below H1, and I expect BM25's exact-token match to survive 10 extra assets partly, because asset entity docs are few against thousands of event-adjacent entities. |
| P5 | H1 minus H3, class mean | between 0 and 2/3 (the noise effect is small to moderate). |
| P6 | Needle seeded-then-dropped by the budget cap, in H3, count of 3 | 0 or 1. |
| P7 | A1/A5 exploratory mean recall, hybrid vs vector-only | hybrid at least 0.20 higher on A5, no meaningful change on A1 (60 uids exceeds the 150-node budget at about 7 events per seed). Low confidence. |
| P8 | Stage 2, if run | H1 correct rate on the lookup class at or above 2/3 mean trial rate; H0 and H2 at 0 correct. Text-to-SQL control stays at 1.0 as in v2. |

Predicted confidence delta: **H-CONCEPT-GRAPH-02: 0, HOLD 2.5/5**, under every outcome here. The owner ruled on 2026-12-04 that this row belongs to -02 because the confounded v2 result is that hypothesis's (see rulings below); the bench measures retrieval recall and not OBDA, so the predicted delta stays 0. **H-CONCEPT-GRAPH-03: HOLD 3.5/5, context block only.** Any move is a gate and owner decision, not an outcome of this file.

## 6. Thresholds and decision rules

The 70% needle-recall gate from the original prereg applies per query, so for a single-needle query it is 1 of 1.

- **Hybrid fix works, v2 miss was the corpus confound:** H1 class mean at least 2/3 and H3 at most 1/3. Reported as: the v2 inconclusive result resolves toward retrieval-under-noise.
- **Hybrid fix works and is noise-robust:** H1 at least 2/3 and H3 within 1/3 of H1. Then the v2 "silent 1.0" lookup result needs a different explanation (BM25 seeded but the traversal or serializer or the model dropped it), and the seeded-then-dropped log (section 4) is the next place to look.
- **Hybrid fix falsified:** H1 at most 1/3. The pre-registered v2 prediction is then cleanly falsified on the un-enlarged corpus.
- **Baseline broken:** H0 above 1/3 (P1 band). Stop and investigate before reading anything else.
- Any arm whose graph fingerprint differs from the recorded one (other than the intended overlay) is void.
- With three needles, differences of one query are not distinguishable from noise across runs of different graph builds; the bench is deterministic given the fingerprint, so the claim is "this graph, this config", not a rate. The report says so.

## 7. Stop rules

1. Ollama or the embedding model unavailable or its name/digest differs from the cached embeddings' metadata: rebuild embeddings once, log it, and if the retrieved top-k for a fixed probe query changes, stop (the arms would not be comparable).
2. Overlay cannot be reproduced exactly from `bench_c_v2_config.py`: stop; do not hand-edit assets.
3. Retrieval of any arm exceeds 30 minutes wall-clock for the three lookup queries: stop and report (hub-entity traversal was intractable in v1 at HOPS 2).
4. Stage 2: abort at the first sign of a paid-model spend beyond the budget in section 8.
5. More than two harness-fix iterations: stop and report, as in the stream-complexity convention.
6. 7-thread cap on every CPU-bound step (`taskset -c 0-6`), box otherwise quiet; this bench has no clock gate because it measures no time.

## 8. Cost and hours

| Phase | Hours |
|---|---|
| Owner read and freeze (including answering questions below) | 0.5 to 1 |
| Harness: a retrieval-only driver that imports `run_graphrag.py` functions, flags for corpus (`store_f` vs overlay) and retrieval (vector vs hybrid), per-needle rank logging; no edit to the existing files | 2 to 3 |
| Retrieval runs, 4 arms x 3 lookup + 2 exploratory queries, local embeddings | 0.5 to 1 (embedding the enlarged graph is the slow part; cached by fingerprint) |
| Stage 2 (optional): 4 arms x 3 queries x 8 trials with a local model at temperature 0 | 1 to 2 local; $0. If a Claude tier is wanted for comparability with v2, 96 calls, and I have not priced it. |
| Score, RESULTS, ledger, publish gate | 1.5 to 2 |
| Total | about 6 to 9 hours, $0 on the local path |

## 9. Primary sources for product facts

- BM25 library: https://pypi.org/project/rank-bm25/ (0.2.2, Apache-2.0, read 2026-12-04); source https://github.com/dorianbrown/rank_bm25 (HTTP 200 only; I did not read it).
- Everything else here is first-party lab material (v1 and v2 results, preregs, `run_graphrag.py`), Tier B for what was measured, single host, synthetic corpus.

## 10. Could not verify

- That `H-CONCEPT-GRAPH-02` is the right hypothesis. In `MASTER-HYPOTHESIS-TRACKER.md` and the v2 results it is the virtual-OBDA-over-OCSF claim ("no safer than probabilistic"), while hybrid retrieval is a GraphRAG mechanism that sits under H-CONCEPT-GRAPH-03. The overnight plan row 24 names -02 and the v2 note says the confound matters to the probabilistic arm; I kept both and predicted delta 0 for -02.
- How the shipped `run_graphrag.py` selects the enlarged overlay (it loads `store_f` at the top; the overlay logic lives in `bench_c_v2_config.py` and the v2 driver and I did not trace the wiring). The harness plan assumes a corpus switch is cheap; if it needs an edit to the existing script, that is a deviation to record.
- Whether v2 ever logged lookup-class retrieval recall (the result file reports only outcome rates), so P4 has no direct v2 recall baseline.
- The embedding model name and digest (read from the code at run time, not restated here).
- Current Ollama model availability beyond `ollama list` (phi4:latest, gemma4:26b seen on 2026-12-04); I have not chosen the stage 2 model.

## 11. Open owner questions

1. Is this H-CONCEPT-GRAPH-02, -03, or both (section 10)?
2. Stage 2 on a local model ($0) or the v2 Claude tiers (cost unpriced) for comparability?
3. Accept that three single-needle queries make a coarse test, or add seeded needle variants (new corpus content, a bigger design)?

## Owner rulings applied 2026-12-04 ("accept recs")

- Row 24 belongs to H-CONCEPT-GRAPH-02, since the confounded result is that hypothesis's.
- Stage 2 runs on Claude tiers, not the local model, which failed the paraphrase and agreement tests.

## Freeze review 2026-12-06 (agent; verdict: NOT freeze-ready, no final file and no hash written)

I traced the wiring that section 10 left untraced, reading code and file dates only. I did not open any v2 context dump under `_frontier/` or any retrieval output, so sections 5 and 6 are still blind to results. Four things block a freeze, and the first two change what the bench is.

1. **The v2 GraphRAG arm did not read the enlarged asset table, on the code as shipped.** `../ocsf-semantic-query/run_graphrag.py:99-103` (`connect()`) registers `asset` from `{STORE_F}/asset.parquet`, the shared 2-asset store, and no line of that file refers to the 12-asset overlay (`bench_c_v2_config.py:28`, `STORE_F_V2_ASSET`). The v2 dump built its GraphRAG graph through `R.connect()` and `R.build_or_load_embeddings` (`dump_benchc_v2.py:60-66`). The cached embeddings in `_work/graphrag/` carry `n: 2504` with files dated 2026-06-08, and the overlay `_work/v2/asset_v2.parquet` is dated 2026-06-17, so the cache predates the overlay and was not rebuilt for it. If that reading is right, the corpus the GraphRAG arm saw did not change between v1 and v2, arm H1 of this draft is the condition v2 already ran, and the sentence in `RESULTS-v2-2026-06-17.md:35` that the enlargement "crowded the lookup needles out" has no mechanism behind it. I could be wrong if another entry point patched `connect()` at run time. A grep of `ocsf-semantic-query/*.py` on 2026-12-06 for `STORE_F_V2_ASSET`, `asset_v2`, `R.STORE_F` and a replaced `asset` view found the overlay read only into `f_asset` views on the SQL side (`bench_c_v2_headtohead.py:225`, `run_metrics_layer.py:42`, `agentic_exec_sql.py:38`, `run_self_consistency.py:99`, `bench_c_v2_1_agentic_score.py:41`) and never into the graph; `gen_a9_assets_v2.py:132` carries a comment that the overlay keeps the v1 columns "so run_graphrag.build_graph reads it", which reads as intent that was not wired; and `_work/v2/` holds no second embedding cache. So I found no override, and the main session should confirm before anything is published on it. This is a finding about a shipped result and it needs its own correction note whatever happens to this bench.
2. **P2's reason does not match the code.** `run_graphrag.py:292-297` builds the BM25 index over `node_documents(g)`, which covers entity nodes only (`ENTITY_NTYPES`: host, ip, instance, user, domain, resource, role). The A2 command line and the A6 event UID live on event nodes (`RESULTS-headtohead-2026-06-16.md:36` names `proc:proc-needle-1`), so BM25 cannot match them by token overlap however the corpus is sized. Only A8's needle, a domain, is an entity. P2 (H1 = 3/3) and the "exact substrings that BM25 matches" reasoning therefore rest on a retrieval path that does not exist, and the honest prior for H1 on the shipped code is 0/3 or 1/3.
3. **Arms H2 and H3 cannot be built by the harness section 8 describes.** An enlarged-corpus graph needs a `connect()` that reads the overlay, which is new graph-construction code and a new embedding build, where the draft assumed "a corpus switch is cheap" and "no edit to the existing files". That is a design change to register, with its hours.
4. **Stage 2 is unpriced.** The 12-04 ruling puts stage 2 on Claude tiers, the draft says "96 calls, and I have not priced it", and the overnight plan's default is $0 with no paid model calls. Stage 2 and P8 have to leave this freeze and come back as a priced amendment, or the freeze has to carry a dollar cap.

Smaller defects, fixed above or to fix in the rewrite: the frontmatter and section 5 still carried the pre-ruling wording on -02 (fixed 2026-12-06); stop rule 6 caps the driver with `taskset -c 0-6`, which does not cap the Ollama daemon that computes the embeddings, so the rewrite must say how the daemon is held to 7 threads (a `num_thread` option on the embedding call, or the daemon started under `taskset`); section 10's last three items are answered (embedding model `nomic-embed-text`, the argparse default, local digest prefix `0a109f422b47`; v2 logged no lookup-class retrieval recall).

Verified and fine as written: `LOOKUP_CLASS = {"A2","A6","A8"}` (`run_graphrag.py:47`); K_SEED 20, HOPS 1, NODE_BUDGET 150, EDGE_BUDGET 300 (`:51-59`); BM25 k1 1.5, b 0.75 (`:297`, `bm25_lite.py:43`); the v1 baseline of 0 of 1 on each of A2, A6 and A8 (`RESULTS-headtohead-2026-06-16.md:27-34`); the v2 prediction text (`BENCH-C-PREREGISTRATION-v2-rerun.md:46-50`); the tracker line for -02 at HOLD 2.5/5 (`MASTER-HYPOTHESIS-TRACKER.md:187`).

### Proposed shape for the rewrite (a proposal, not registered; predictions to be written fresh)

| Arm | Retrieval | Corpus | Status |
|---|---|---|---|
| H0 | vector only, entity docs | shared store, 2 assets | v1 condition, replication |
| H1 | vector + BM25 over entity docs | shared store | the v2 condition as it ran, if blocker 1 is confirmed; replication with recall logged |
| H1e | vector + BM25 over entity and event docs | shared store | the fix the v2 addendum described in intent; it changes addendum section 4 and needs an owner ruling, since it is a new retrieval design |
| H2, H3 | as H0 and H1 (or H1e) | 12-asset overlay through an overlay-aware `connect()` | only after that build exists; this is the first time the enlargement would be tested |

What unblocks a freeze: the main session confirms or refutes blocker 1; the owner rules on H1e (a new arm) and on whether stage 2 is dropped or priced; then the predictions are rewritten against the code as it is, by someone who has still not read the v2 context dumps.
