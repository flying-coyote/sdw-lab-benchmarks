# catalog-pep-local

Local arm of the CATALOG-PEP benchmark (`PREREGISTRATION-2026-12-06.md`, frozen at commit `4601667`).
Do NOT edit `PREREGISTRATION-2026-12-06.md`; its sha256 is verified against line 1 of `PREREGISTRATION-2026-12-06.md.sha256`.

- Stack: Apache Polaris `1.9.0`, Polaris admin tool `1.9.0`, OPA `1.22.4`, Postgres `16.16`, local MinIO digest (`minio/minio@sha256:14cea493...`, `pull_policy: never`), Trino `484`, Spark `4.1.4` (`local[4]`).
- Thread/CPU pin: every container uses `cpuset: "0-6"`; host clients run under `taskset -c 0-6` with DuckDB `SET threads = 4`.
- Host ports: OPA `127.0.0.1:8281`, Polaris API `127.0.0.1:18181`, Polaris management `127.0.0.1:18182`, MinIO `127.0.0.1:19000` (avoids `moar-*` ports `8181`/`8182`).
- Superseded draft moved to `archive/PREREGISTRATION-DRAFT-2026-12-04.md`.
