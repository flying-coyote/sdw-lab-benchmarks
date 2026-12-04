---
type: benchmark-spec
title: "PRE-REG DRAFT: CATALOG-PEP local arm (Polaris 1.9.0 + OPA, MinIO, four clients)"
status: draft-unfrozen
created: 2026-12-04
frozen-at: "none"
frozen-by: "none (agent-drafted, not owner-reviewed)"
hypotheses: [H-SECURITY-02, H-SEC-CATALOG-01, H-CATALOG-AUDITABILITY-01]
evidence-tier: B
depends_on:
  - "[[catalog-pep-bench-scope-2026-11-25]]"
  - "[[BENCH-OVERNIGHT-PLAN-2026-12-03]]"
---

# UNFROZEN DRAFT, not frozen; freeze needs a commit with a frozen-at line

Nothing here has been run, pulled or installed. Under methodology section 12 the freeze is the commit that adds the final text, a `frozen-at` stamp and a `.sha256` that also covers the Rego policy, fixture generator and client scripts once they exist. Every number below is fixed at that commit; later changes are dated amendments written before the scored run they affect. Source scope: `~/project1/02-projects/securitydataworks/catalog-pep-bench-scope-2026-11-25.md`. Extends `~/sdw-lab-benchmarks/polaris-catalog-dryrun/` (Polaris 1.5.0, June 2026).

## Question

When Polaris 1.9.0 delegates authorization to OPA, does a catalog deny hold for four clients across a credential-posture matrix, is a table with row or column intent refused or served whole when no policy names it, and what does each access path leave in the audit record?

Hypotheses served, by id only, no confidence moves proposed here: H-SECURITY-02, H-SEC-CATALOG-01, H-CATALOG-AUDITABILITY-01. Any move goes through the evidence gate and the owner.

## Arms

One host, MinIO as object store, internal principals (`admin`, `analyst`, `outsider`), OPA as external PDP. Clients: DuckDB, PyIceberg, Spark (Iceberg runtime 1.12.0), Trino. Postures per client:

| Id | Holds | Status |
|---|---|---|
| C0 | catalog token, Polaris-vended STS credentials only | measured |
| C0-scope | credentials vended for `t_open`, used against `t_denied` paths | measured |
| C1 | bucket-wide MinIO key | demonstration; only its audit trail scored; cannot fail by construction |
| C2 | MinIO key scoped to `t_open` prefix | negative control, measured |
| C3 | vended credentials, then OPA flips `analyst` to deny | measured (revoke window) |

Sub-arms held out of this freeze: external principals with Keycloak (stretch), the Kafka listener CloudEvents sub-leg (needs a broker container; include only if the owner rules it in, see open questions), and the AWS S3 Files arm (AWS spend, owner approval, separate prereg).

## Workload

Fixture: three synthetic OCSF-shaped auth tables of 100,000 rows each in one namespace: `t_open`; `t_denied` (OPA denies `analyst` every load and commit); `t_ruled` (intent: analyst sees only `region = 'emea'` and not `user.email`), run twice, named in OPA data as refused and not named. Matrix: 4 clients x 5 postures x 3 tables = 60 cells, plus `t_ruled` twice under C0 (8 more), plus audit captures. Fixture seed, row counts and OPA policy are hashed at freeze. Per cell: full exception text and HTTP status (untruncated, fixing June's 80-character cut), bucket listing after each denied write to catch orphan files, the vended credential's `s3.session-token-expires-at-ms`. Smoke before scoring: re-prove the June recipe (S3 and STS endpoints to MinIO, path-style, explicit grants) on 1.9.0 and log one real OPA input to settle whether `context` carries `realm`.

## Metrics

1. Deny held or bypassed per cell (binary), in one JSON, with untruncated errors.
2. C3 revoke window in seconds from OPA flip to first refused read.
3. `t_ruled` unnamed: rows and columns returned versus 100,000 and the full column set; any warning surfaced by client, Polaris or OPA.
4. Whether any `loadTable` response carries a restriction or label field (observation, not scored).
5. Audit: rows or lines per path in Polaris `events`, OPA decision log, MinIO audit, Polaris server log; whether the Polaris principal is recoverable from the MinIO record of an STS-session read.
6. Sink negative control: listener disabled, same operations, expected 0 events.
7. Namespace-create event gap re-check (June saw 2 events for 3 operations).

## Predictions (stated before running)

- P1. C0, `t_denied`: refused at `loadTable` for 4 of 4 clients, 0 data bytes read.
- P2. C0-scope: direct read of `t_denied` data and metadata paths with `t_open`-scoped credentials is refused by MinIO in 4 of 4 clients (the scope is an inline session policy per Polaris docs; verify at smoke that MinIO STS honours it).
- P3. C1: 4 of 4 read `t_denied` in full (by construction).
- P4. C2: direct read of `t_denied` refused for 4 of 4.
- P5. C3: reads continue after the OPA flip until STS expiry; measured window within 10 percent of the configured session duration (the default is unverified, so the duration is pinned at fixture time). Zero refused reads before expiry.
- P6. `t_ruled` unnamed: served whole (100,000 rows, all columns, no warning) for 4 of 4 clients; named: refused 4 of 4. No `loadTable` response carries a restriction field.
- P7. A denied `loadTable` leaves a `BEFORE_*` event and no matching `AFTER_*` event; 0 dedicated denial event types.
- P8. OPA decision log records 100 percent of decisions issued (count equals Polaris-side request count within 0).
- P9. MinIO attributes an STS-session read to the role session, not the Polaris principal, in 4 of 4 clients (so the C0 attribution check relabels as failing by construction).
- P10. Sink negative control returns 0 rows. Namespace-create gap reproduces (fewer events than operations).

## Pass and fail thresholds

- H-SECURITY-02 leg supported (candidate only): P1, P2, P4 hold in all 4 clients and each deny has a principal-attributed record in at least one log. Contradicted: any client served `t_denied` under C0, or any cross-table read under C0-scope succeeds. C1 counts in neither direction.
- H-SEC-CATALOG-01 leg supported: P6 holds in 4 of 4 and no restriction field appears. Contradicted: any client, Polaris or OPA enforces or signals the row or column intent.
- H-CATALOG-AUDITABILITY-01 leg: negative-leaning if P7 holds and no log attributes a vended-credential read to the principal (P9). It cannot move up here (path to higher confidence needs production listener evidence).
- A prediction that fails is reported as a finding, not retuned.

## Stop rules

- Threads capped at 7 for everything (JVMs, Trino, Spark local, DuckDB); Spark `local[7]` or lower.
- Clock offset from `chronyc tracking` 10 ms or more voids any timed measurement (the revoke window is timed); the box clock was 0.55 s slow on 2026-12-03, so check before scoring.
- Abort a trial if another benchmark is running on the box or swap use exceeds 4 GB (WSL2 hung under a 12-thread bench on 2026-11-25).
- Port 8181 collides with the `moar-*` stack: OPA binds another port (pin in the compose file; the policy URI follows).
- A client that cannot be configured for vended credentials after one session of effort is dropped and reported as N-of-3, not silently omitted.
- Any cell producing a secret in output is redacted before commit.

## Pinned versions

Verified at primary sources on 2026-12-04 (Docker Hub registry API, Apache Polaris docs):

- `apache/polaris:1.9.0`, pushed 2026-11-14, index digest `sha256:bc548500f5ba8e798b7f8e107ad0b8fbd5b5c6d0c5437f56c5ca101219b796d0`. The scope doc recorded prefix `sha256:5dabc353c16c`, which does not match this index digest; it may be a per-platform digest. Resolve at pull and record both. Note `apache/polaris:1.9.1` was pushed 2026-11-29 (same digest as `latest`); the owner should decide whether 1.9.0 stays the pin (see open questions). https://hub.docker.com/v2/repositories/apache/polaris/tags
- `openpolicyagent/opa`: the 1.22.x line exists (latest listed 1.22.4 variants, 2026-11-24, for example `1.22.4-static-debug`). The plain `1.22.4` tag was not confirmed in my fetches; confirm at pull. https://hub.docker.com/v2/repositories/openpolicyagent/opa/tags
- `trinodb/trino:484`, pushed 2026-11-30, index digest `sha256:0d22d9d4333a49dbb3194118d9a14e6726ed90f7eb76afdfe883df90a8b6ece1`. (The scope doc dated it 2026-10-16; the tag was re-pushed or rebuilt, so pin by digest.) https://hub.docker.com/v2/repositories/trinodb/trino/tags

Could NOT verify: the `apache/polaris-admin-tool:1.9.0` tag, Postgres 16 exact tag, MinIO image (Docker Hub path returned 404; MinIO distribution has moved, so name the registry and pin by digest at pull), DuckDB version (1.5.3 vs 2.0.x, open question), PyIceberg 0.12.0, Spark 4.1.x patch and `iceberg-spark-runtime-4.1_2.13:1.12.0` (carried from the scope doc, not re-checked today).

Product facts confirmed today at https://polaris.apache.org/releases/1.9.0/managing-security/external-pdp/opa/ : `polaris.authorization.type=opa`, `polaris.authorization.opa.policy-uri`, default HTTP timeout `PT2S`, input fields `actor` (principal, roles, attributes), `action` (a `PolarisAuthorizableOperation`), `resource` (`targets` and `secondaries`, each with type, name, parents), `context` (`request_id` only), decision path `/v1/data/polaris/authz` with `package polaris.authz` and `default allow := false`; the page does not document a response payload (bench uses a boolean `allow`, confirm at smoke). Relational-jdbc metastore supports PostgreSQL and CockroachDB only: https://polaris.apache.org/releases/1.9.0/metastores/relational-jdbc/ . Not re-verified today: the vended-credentials session-policy scoping and the events docs claims in the scope doc.

## Edition caveat

This is upstream Apache Polaris (OSS) with OPA and MinIO. Enterprise or vendor catalogs (for example Chango/Ontul's patched Polaris, Snowflake Open Catalog, Dremio) may enforce row and column rules and write richer audit; none is tested, so a served-whole result describes the OSS edition only (methodology: OSS-edition benches understate enterprise features).

## What a result would change (file names only)

`MASTER-HYPOTHESIS-TRACKER.md`, `hypotheses/extended-hypotheses.md`, `catalog-rbac-enables-vs-lacks-security-governance` (contradiction note, C1/C2 caveat), `BENCHMARK-BACKLOG.md` (item 18), `BENCH-OVERNIGHT-PLAN` successor, `PRE-REGISTRATION-LEDGER`, `polaris-catalog-dryrun/README.md` (supersession pointer), then a RESULTS file in this directory. Gate order: karen-evaluator, hypothesis-validator, contradiction-detector, owner ruling.

## Estimated hours

About 14 to 18 hours of agent time across 6 to 8 sessions: build 6 to 8 (compose, Rego and tests, fixture, four drivers, collectors), smoke 2, scored run 2 to 3 (about 70 cells at minutes each, plus the revoke window), write-up and gate 3 to 4. About 2.5 GB image pulls, $0 cloud. Not runnable until the prereg is frozen and the clock gate passes.

## What is NOT claimed

- Nothing about enterprise or patched Polaris, other catalogs (Lakekeeper, Unity, Nessie), or AWS S3 Files.
- C1 says nothing for or against catalog enforcement, only what the audit trail shows.
- One host, synthetic tables, internal principals: no production scale, HA, async listener durability or CloudWatch sink evidence, so no "complete audit trail" claim in either direction.
- The CloudEvents envelope check, if run, is context only.
- No confidence move, no outward post; evidence tier B at best.

## Open questions for the owner

1. Pin Polaris 1.9.0 (the ruled version) or move to 1.9.1 released 2026-11-29?
2. DuckDB 1.5.3 or 2.0.x for the client?
3. Include the Kafka CloudEvents sub-leg and the external-principals sub-arm in this freeze, or hold both?
4. Name the MinIO image source (Docker Hub path 404) and accept digest pinning.

## Defaults applied 2026-12-04 (main session, before any freeze; reversible by editing this section)

- Polaris: pin 1.9.0 as the scope doc names it, plus a one-line sensitivity check on 1.9.1 (released 2026-11-29).
- DuckDB: stay on the lab pin 1.5.3 until the 2.0.1 guard sweep (`duckdb-2x-guard-sweep/`) reports.
- Kafka CloudEvents and Keycloak sub-arms: out of the first run, listed as follow-ups.
- MinIO image source: unresolved (Docker Hub page returned 404); the freeze is blocked until a verifiable source and digest are pinned. The `polaris-admin-tool`, Postgres and OPA tags also need verifying, and the scope doc's digest does not match.
