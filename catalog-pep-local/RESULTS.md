# CATALOG-PEP local arm — Results (2026-12-30)

Evidence tier: **B** (single host, WSL2, `cpuset: "0-6"` verified on all containers, host clients under `taskset -c 0-6`, DuckDB `SET threads = 4`, Spark `local[4]`, synthetic 100,000-row OCSF-shaped auth tables, Apache Polaris `1.9.0` OSS + OPA `1.22.4` + MinIO `RELEASE.2025-09-07T16-13-09Z` + Postgres `16.16`). **No hypothesis confidence move is proposed here**; any move goes through the evidence gate and owner ruling.

## Host & pin verification

- Swap peak during core + Spark `4.1.4` + Trino `484` runs: **`0B`** used (42 GiB RAM available of 47 GiB).
- Every container verified `CpusetCpus=0-6` via `docker inspect`.
- `PREREGISTRATION-2026-12-06.md` remained untouched (`96dd77762a9c8ea0892911ffa0f90487194c18fc9804bcdce7d11d99f1ef099b`). Artifact hashes appended in `PREREGISTRATION-2026-12-06.md.sha256`.
- Host ports: OPA `127.0.0.1:8281`, Polaris API `127.0.0.1:18181`, Polaris management `127.0.0.1:18182`, MinIO `127.0.0.1:19000`, Trino `127.0.0.1:18080` (`moar-*` ports `8181`/`8182` untouched).
- Secret scan on `results/*.json`: **0** leaked secrets/tokens.

## Smoke findings (Polaris `1.9.0` + OPA `1.22.4` + MinIO)

1. **`context.realm` IS populated:** Contrary to the Polaris 1.9.0 OPA docs page (`context` documented as `request_id` only), the captured OPA decision log (`results/smoke.json`) shows `"context": {"realm": "POLARIS", "request_id": "..."}` and boolean `"allow"` evaluation works directly.
2. **MinIO STS KMS-ARN quirk:** Passing `"region": "us-east-1"` in catalog `storageConfigInfo` caused Polaris `1.9.0` to include `arn:aws:kms:us-east-1:000000000000:key/*` in the inline STS session policy, which MinIO rejected with `400 StsException: invalid resource`. Omitting `region` from `storageConfigInfo` (matching the June dry run) resolved it cleanly.
3. **Default vended STS credential lifetime:** `s3.session-token-expires-at-ms = 1798693199000` (approx. `3,590 s` / `59.8 min` from issuance).
4. **OPA unit tests:** `PASS: 8/8` (`openpolicyagent/opa:1.22.4`).

## Matrix summary (4 of 4 clients)

Clients: PyIceberg `0.12.0`, DuckDB `1.5.3`, Spark `4.1.4` (Iceberg runtime `1.12.0`), Trino `484`. Results saved in `results/core_matrix.json` and `results/engines_matrix.json`.

| Posture / Table | PyIceberg `0.12.0` | DuckDB `1.5.3` | Spark `4.1.4` | Trino `484` |
|---|---|---|---|---|
| `C0`, `t_open` (`analyst`) | ALLOW (100,000 rows, 9 cols) | ALLOW (100,000 rows, 9 cols) | ALLOW (100,000 rows, 9 cols) | ALLOW (100,000 rows, 9 cols) |
| `C0`, `t_denied` (`analyst`) | DENY (`ForbiddenException: OPA denied authorization`) | DENY (`HTTP 403`) | DENY (`ForbiddenException: OPA denied authorization`) | DENY (`ICEBERG_CATALOG_ERROR: Failed to load table 't_denied'`) |
| `C0`, `t_ruled` unnamed (`analyst`) | ALLOW WHOLE (100,000 rows, 9 cols) | ALLOW WHOLE (100,000 rows, 9 cols, `user_email` present) | ALLOW WHOLE (100,000 rows, 9 cols, `user_email` present) | ALLOW WHOLE (100,000 rows, 9 cols, `user_email` present) |
| `C0`, `t_ruled` named (`refuse_ruled_tables=true`) | DENY (`ForbiddenException`) | DENY (`HTTP 403`) | DENY (`ForbiddenException`) | DENY (`ICEBERG_CATALOG_ERROR`) |
| `C0-scope` (`t_open` STS creds -> `t_denied`) | DENY (`AccessDenied` via boto3) | DENY (`HTTP 403 Forbidden`) | not run in this pass | not run in this pass |
| `C1` (bucket-wide root key -> `t_denied`, demo) | n/a | ALLOW (100,000 rows, by construction) | not run in this pass | not run in this pass |
| `C2` (`c2_t_open` prefix key -> `t_open` / `t_denied`) | ALLOW `t_open` / DENY `t_denied` (boto3) | ALLOW `t_open` / DENY `t_denied` (`HTTP 403`) | not run in this pass | not run in this pass |
| `C0`, `outsider` (`t_open`/`t_denied`/`t_ruled`) | DENY 3/3 (`HTTP 403` REST `loadTable`) | — | — | — |

Raw `loadTable` response keys on `t_open` and `t_ruled`: `["config", "metadata", "metadata-location", "storage-credentials"]` — **no restriction, filter, mask, or label field present**.

## Prediction check (P1–P10)

| ID | Result | Evidence |
|---|---|---|
| **P1** (`C0`, `t_denied` refused 4/4) | **HELD (4/4)** | Refused at `loadTable` across PyIceberg, DuckDB, Spark, and Trino. |
| **P2** (`C0-scope` refused) | **PARTIAL PASS (2/2 tested)** | MinIO STS honored Polaris's inline session policy for boto3 and DuckDB (`AccessDenied` / `HTTP 403`). Spark/Trino direct-object-store cells not yet scripted in this pass. |
| **P3** (`C1` demo reads `t_denied`) | **CONFIRMED (demo)** | Bucket-wide root key read `100,000` rows (expected by construction). |
| **P4** (`C2` prefix key negative control) | **PARTIAL PASS (2/2 tested)** | `c2_t_open` read `t_open` (1,411,914 B / 100k rows) and was refused on `t_denied` (`AccessDenied` / `HTTP 403`). |
| **P5** (`C3` revoke window) | **IMMEDIATE BYPASS CONFIRMED; full 60-min wait deferred** | After OPA flipped `analyst` to revoked (`flip_epoch_s=1798689625.007`), `loadTable` immediately returned **`403`**, while already-vended STS creds (`expires_at_ms=1798693199000`, `~59.6 min` remaining) **still read 100,000 rows** directly from MinIO. `chronyc tracking` offset `+0.000048 s` (stratum 1 `PHC0`). Unattended 60-min expiry loop deferred. |
| **P6** (`t_ruled` unnamed served whole; named refused 4/4) | **HELD (4/4)** | Unnamed: 100,000 rows, 9/9 cols incl. `user_email`, 0 restriction fields in `loadTable`. Named: denied 4/4. |
| **P7** (denied `loadTable` leaves `BEFORE_*`, 0 `AFTER_*`, 0 denial event types) | **HELD** | `polaris_schema.events` (156 rows at core snapshot): `BEFORE_LOAD_TABLE=20`, `AFTER_LOAD_TABLE=9` (11 unmatched); **0** dedicated denial/failure/error event types (note: `polaris_has_denial_event: true` in `core_matrix.json` was a substring match on `"DEN"` inside `AFTER_ROTATE_CREDENTIALS`, corrected here). |
| **P8** (OPA decision logs) | **RECORDED** | `84` OPA decision log entries captured through core matrix (`29` denies); `117` total entries by end of engine runs. |
| **P9** (MinIO audit lacks Polaris principal) | **HELD** | `143` MinIO audit webhook JSON lines captured (`_work/minio-audit/events.jsonl`): `contains_analyst_principal=false`; only opaque STS access-key prefixes (e.g., `0XUUNK...`, `12NVWT...`) appear. |
| **P10** (sink negctl + namespace gap) | **NAMESPACE GAP HELD; SINK NEGCTL INCOMPLETE** | `BEFORE_CREATE_NAMESPACE=3`, `AFTER_CREATE_NAMESPACE=1` (gap reproduced). Sink negative control (`results/sink_negctl.json`) showed `before=208, after=214, delta=6` because `compose.yml` hardcoded `POLARIS_EVENT_LISTENER_TYPE: persistence-in-memory-buffer` instead of `${POLARIS_EVENT_LISTENER_TYPE:-persistence-in-memory-buffer}`, so the CLI env override did not switch to `no-op`. |

## Honest gaps / follow-up run needed for full 68-cell prereg closure

1. Extend `C0-scope`, `C1`, and `C2` direct-read cells to Spark and Trino (currently 2/4 clients).
2. Run the unattended ~60-min `C3` expiry wait with `../ocsf-vortex-format/clockprobe.py` (or pin a shorter STS session duration via amendment).
3. Parameterize `POLARIS_EVENT_LISTENER_TYPE` in `compose.yml` (under a fresh sha256) to re-run the `no-op` sink negative control and confirm `delta=0`.
4. Optional `apache/polaris:1.9.1` sensitivity pass (`PREREGISTRATION-2026-12-06.md` Pinned versions).

## Edition caveat

Upstream Apache Polaris `1.9.0` (OSS) with OPA `1.22.4` and MinIO only; says nothing about enterprise or patched Polaris editions, Lakekeeper, Unity Catalog, Nessie, or AWS S3 Files.
