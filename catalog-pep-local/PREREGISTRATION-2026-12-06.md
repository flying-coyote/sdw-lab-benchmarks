---
type: benchmark-spec
title: "PRE-REG: CATALOG-PEP local arm (Polaris 1.9.0 + OPA, MinIO, four clients)"
status: freeze-ready
created: 2026-12-06
frozen-at: "pending main-session freeze commit"
frozen-by: "pending main session (agent-drafted 2026-12-04, freeze review by an agent 2026-12-06; not owner-reviewed, $0 local bench)"
supersedes-draft: PREREGISTRATION-DRAFT-2026-12-04.md
hypotheses: [H-SECURITY-02, H-SEC-CATALOG-01, H-CATALOG-AUDITABILITY-01]
evidence-tier: B
depends_on:
  - "[[catalog-pep-bench-scope-2026-11-25]]"
  - "[[BENCH-OVERNIGHT-PLAN-2026-12-03]]"
---

# PRE-REG: CATALOG-PEP local arm (2026-12-06)

Nothing here has been run, pulled or installed. Under methodology section 12 the freeze is the main session's commit of this file with `PREREGISTRATION-2026-12-06.md.sha256` beside it. The hash was computed over this text with `frozen-at` reading "pending main-session freeze commit", so the commit hash goes in the commit message and the ledger row, and editing the `frozen-at` line afterwards would break the hash. The hash file gains the Rego policy, fixture generator, compose file and client scripts once they exist and before the first scored cell. Every number below is fixed at that commit; later changes are dated amendments written before the scored run they affect. Source scope: `~/project1/02-projects/securitydataworks/catalog-pep-bench-scope-2026-11-25.md`. Extends `~/sdw-lab-benchmarks/polaris-catalog-dryrun/` (Polaris 1.5.0, June 2026).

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

Fixture: three synthetic OCSF-shaped auth tables of 100,000 rows each in one namespace: `t_open`; `t_denied` (OPA denies `analyst` every load and commit); `t_ruled` (intent: analyst sees only `region = 'emea'` and not `user.email`), run twice, named in OPA data as refused and not named. Matrix: 4 clients x 5 postures x 3 tables = 60 cells, plus the second `t_ruled` pass under C0 for 4 clients x 2 OPA-data states (8 more), 68 cells in all, plus audit captures. Fixture seed, row counts and OPA policy are hashed at freeze. Per cell: full exception text and HTTP status (untruncated, fixing June's 80-character cut), bucket listing after each denied write to catch orphan files, the vended credential's `s3.session-token-expires-at-ms`. Smoke before scoring: re-prove the June recipe (S3 and STS endpoints to MinIO, path-style, explicit grants) on 1.9.0 and log one real OPA input to settle whether `context` carries `realm`.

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

- Threads capped at 7 for everything (overnight plan 2026-12-03, section 5). Every container (Polaris, the admin tool, OPA, MinIO, Postgres, Trino, Spark) is held to cpuset 0-6 by `cpuset: "0-6"` in the compose file and checked with `docker inspect` before scoring; a container found outside 0-6 voids the cells run while it was. Host clients (DuckDB, PyIceberg, the drivers and collectors) run under `taskset -c 0-6`. Spark runs `local[4]` and DuckDB `SET threads = 4`; a JVM inside a cpuset sizes its pools from the cpuset, so Trino and Polaris need no extra flag.
- Clock: the C3 revoke window is the only timed metric. A 2-second wall-clock probe (`../ocsf-vortex-format/clockprobe.py`) runs through every C3 cell, and the cell is void if a consecutive probe delta differs from the sampling interval (2 s plus loop time) by more than 50 ms or the probe has a gap over 10 s inside the cell, which is the step test the owner ruled for the stream benches in `../stream-complexity/PREREGISTRATION-2026-12-04-ADDENDUM-2-VOID-RULE.md`; I apply it here by analogy and that is my choice, not a ruling on this bench. The `chronyc tracking` offset is logged at the start and end of each C3 cell and reported, not gating, because the PHC and NTP sources on this box disagree by about 0.785 s (same addendum). A voided C3 cell is re-run once.
- Abort a trial if another benchmark is running on the box or swap use exceeds 4 GB (WSL2 hung under a 12-thread bench on 2026-11-25).
- Ports: host 8181 and 8182 are published by the `moar-*` stack (`~/security-data-that-works/docker/compose.yml:115,196`, iceberg-rest and lakekeeper), and they are also the defaults of both OPA (8181) and Polaris (8181 API, 8182 management; the June dry run published `-p 8181:8181 -p 8182:8182`, `../polaris-catalog-dryrun/README.md:24`). So this bench publishes OPA on host **8281**, Polaris API on host **18181** and Polaris management on host **18182**; none of the three appears in either compose tree or in `ss -ltn` on 2026-12-06. Inside the compose network the containers keep their default ports, so `polaris.authorization.opa.policy-uri` is `http://opa:8181/v1/data/polaris/authz` and does not change. MinIO, Postgres and Trino publish no host port unless a host client needs one, and any that is published is checked against `ss -ltn` first and written in the compose file. If a pinned host port is taken at bring-up, stop; do not stop or re-port the `moar-*` stack.
- A client that cannot be configured for vended credentials after one session of effort is dropped and reported as N-of-4, not silently omitted. The "4 of 4" predictions are then read against the clients that ran, and the dropped client is named in every table.
- Any cell producing a secret in output is redacted before commit.

## Pinned versions

Re-verified on 2026-12-06 against the Docker Hub registry API (index digests unless marked) and the local image store. Nothing was pulled. Each image is referenced by digest in the compose file, never by a floating tag.

| Component | Pin | Source and note |
|---|---|---|
| Polaris | `apache/polaris:1.9.0@sha256:bc548500f5ba8e798b7f8e107ad0b8fbd5b5c6d0c5437f56c5ca101219b796d0` | pushed 2026-11-14. The scope doc's prefix `sha256:5dabc353c16c` is the amd64 manifest under this index, so the two agree. |
| Polaris, sensitivity check only | `apache/polaris:1.9.1@sha256:f2a9a03f4e6ef40045c629bbd0d83d404f638e5900759438f5f4b6711a93d61c` | pushed 2026-11-29. One pass of the C0 `t_denied` and `t_ruled` cells, reported beside the 1.9.0 result and never pooled with it. |
| Polaris admin tool | `apache/polaris-admin-tool:1.9.0@sha256:9ec2467615132f6a837b13fcbb8be23d770c0ffa5a8bb90faf8ebdf513ab14a0` | tag confirmed 2026-12-06. |
| OPA | `openpolicyagent/opa:1.22.4@sha256:ff50f50332ff9e722ffafe2658c195ced1f9b6d4f3064000c2ecfa8cdf7acccf` | plain tag confirmed 2026-12-06. 1.23.0 exists and is not used. |
| Trino | `trinodb/trino:484@sha256:0d22d9d4333a49dbb3194118d9a14e6726ed90f7eb76afdfe883df90a8b6ece1` | pushed 2026-11-30 (a re-push; the scope doc dated the tag 2026-10-16). |
| Postgres (Polaris metastore) | `postgres:16.16@sha256:ce81150802644ddfac1db4da9e63be6f2a3818aa6ee98a7a28838aeea65dc37a` | pushed 2026-11-26. |
| MinIO | `minio/minio@sha256:14cea493d9a34af32f524e538b8346cf79f3321eff8e708c1e2960462bd8936e` (`RELEASE.2025-09-07T16-13-09Z`) | The image is on this host's disk with that `RepoDigests` value, so the run needs no pull and keeps the object store the June dry run used. The `minio/minio` repository no longer resolves on Docker Hub (404 on 2026-12-04 and 2026-12-06), so a fresh clone cannot pull this digest; the README says so. If the local image is missing at bring-up, the fallback is `cgr.dev/chainguard/minio@sha256:3afa53f93cbc0f3301d3d0fb455a66462b0195f0010d587c2f589dcec0a6627e` (already used at `../deterministic-routing-noncircular/compose.yml:17`), entered as a dated amendment before any scored cell. |
| Spark client | `apache/spark:4.1.4-scala2.13-java21-python3-ubuntu@sha256:847f91f8bb2f28d632064dfe632d423020f8fd60b27c7704c0e5bf5b0c6432c7` with `org.apache.iceberg:iceberg-spark-runtime-4.1_2.13:1.12.0` | image pushed 2026-10-28; runtime metadata on `repo1.maven.org` returned 200 with 1.12.0 on 2026-12-06. |
| PyIceberg | 0.12.0 | pinned in the bench `requirements.txt`; the PyPI version was carried from the scope doc and is confirmed at install (no install was done for this text). |
| DuckDB | 1.5.3 | the lab pin; see Defaults. |

Product facts confirmed on 2026-12-04 at https://polaris.apache.org/releases/1.9.0/managing-security/external-pdp/opa/ : `polaris.authorization.type=opa`, `polaris.authorization.opa.policy-uri`, default HTTP timeout `PT2S`, input fields `actor` (principal, roles, attributes), `action` (a `PolarisAuthorizableOperation`), `resource` (`targets` and `secondaries`, each with type, name, parents), `context` (`request_id` only), decision path `/v1/data/polaris/authz` with `package polaris.authz` and `default allow := false`; the page does not document a response payload (bench uses a boolean `allow`, confirm at smoke). Relational-jdbc metastore supports PostgreSQL and CockroachDB only: https://polaris.apache.org/releases/1.9.0/metastores/relational-jdbc/ . Not re-verified since the scope doc: the vended-credentials session-policy scoping and the events docs claims in the scope doc.

## Edition caveat

This is upstream Apache Polaris (OSS) with OPA and MinIO. Enterprise or vendor catalogs (for example Chango/Ontul's patched Polaris, Snowflake Open Catalog, Dremio) may enforce row and column rules and write richer audit; none is tested, so a served-whole result describes the OSS edition only (methodology: OSS-edition benches understate enterprise features).

## What a result would change (file names only)

`MASTER-HYPOTHESIS-TRACKER.md`, `hypotheses/extended-hypotheses.md`, `catalog-rbac-enables-vs-lacks-security-governance` (contradiction note, C1/C2 caveat), `BENCHMARK-BACKLOG.md` (item 18), `BENCH-OVERNIGHT-PLAN` successor, `PRE-REGISTRATION-LEDGER`, `polaris-catalog-dryrun/README.md` (supersession pointer), then a RESULTS file in this directory. Gate order: karen-evaluator, hypothesis-validator, contradiction-detector, owner ruling.

## Estimated hours

About 14 to 18 hours of agent time across 6 to 8 sessions: build 6 to 8 (compose, Rego and tests, fixture, four drivers, collectors), smoke 2, scored run 2 to 3 (68 cells at minutes each, plus the revoke window), write-up and gate 3 to 4. About 2.5 GB image pulls, $0 cloud, no paid model calls. Not runnable until the prereg is frozen.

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

## Defaults applied 2026-12-04 (main session, before the freeze; part of the frozen text)

- Polaris: pin 1.9.0 as the scope doc names it, plus a one-line sensitivity check on 1.9.1 (released 2026-11-29).
- DuckDB: stay on the lab pin 1.5.3 until the 2.0.1 guard sweep (`duckdb-2x-guard-sweep/`) reports.
- Kafka CloudEvents and Keycloak sub-arms: out of the first run, listed as follow-ups.
- MinIO image source: resolved 2026-12-06 by pinning the digest of the image already on this host (see Pinned versions), with a Chainguard fallback as an amendment. The `polaris-admin-tool`, Postgres and OPA tags were verified the same day and the scope doc's digest prefix turned out to be the amd64 manifest of the pinned index.

## Freeze review 2026-12-06 (agent, before any freeze)

Changed from the 12-04 draft: the matrix count (68 cells, was "about 70"), the thread-cap mechanism (cpuset on containers, since `taskset` on a client does not cap a server), the clock rule (step test in place of the 10 ms offset gate), named host ports for OPA and Polaris, "N-of-4" for a dropped client (was "N-of-3" against four clients), and the pin table. Open questions 1 to 4 above are answered by the Defaults section and the pin table; they are kept as the record of what was asked. Predictions P1 to P10, thresholds and arms are unchanged. Two things stay open by design and are named so they are not missed: the 68-cell count is my reading of the draft's "8 more" (4 clients x 2 OPA-data states of `t_ruled` under C0, on top of the base 60), and the STS session duration that P5 is measured against is not fixed in this text, so it must be entered as a dated amendment, with the Polaris and MinIO minimums cited, before any C3 cell is scored.
