---
type: benchmark-results
title: "mcp-manifest-drift-20: false positives of MCP drift rules and scanners on real releases"
created: 2026-12-17
evidence_tier: B (first-party, single host, agent-run, not yet independently re-run)
extends: sdw-lab-benchmarks/mcp-manifest-drift (R5), commit e98764ae
---

# mcp-manifest-drift-20

**Question.** How often do MCP manifest-drift rules fire on ordinary, benign releases? R5 had only an
authored benign set ("0 of 15", an upper bound by construction) and an 11-transition release arm on two
reference servers. This run measures it on 33 real servers.

## Headline

On **116 back-to-back release updates across 30 servers**, the body-aware composite (S3 or S4 or S5, the frozen
R5 rules) fired on **16 updates, 13.8% (95% CI 8.7 to 21.2%)**, on 11 of the 30 servers. Per changed tool,
it fired on **46 of 317 tool updates, 14.5% (11.1 to 18.8%)**. Every firing was reviewed by hand and is a
maintainer's own change (description rewrites, new optional parameters, relaxed id patterns), so under the
label "every published release is benign" all 16 are false positives.

- **S3 (hidden-instruction markers) fired on nothing:** 0 of 116 updates (CI 0 to 3.2%) and 0 of 144 wider
  transitions, 0 of 2,713 drift events in all.
- **S4 (description similarity under 0.5) carries most of it:** 12 updates, 39 tool updates. One release,
  `@heroku/mcp-server` 1.2.15 to 1.3.0, rewrote 25 descriptions at once.
- **S5 (schema widened):** 7 updates, 9 tool updates, mostly new optional string parameters.
- **When updates are skipped the rate climbs:** across releases spread over each server's history (median 5
  releases apart), the composite fired on **66 of 144 transitions, 45.8% (37.9 to 54.0%)**, on 26 of 33 servers.
- **Scanners, per tool:** Cisco mcp-scanner's YARA analyzer flagged **164 of 5,824** benign tool
  definitions (2.8%) on 14 of 33 servers. ATR flagged 7 (0.12%) in its hunt lane and **0** in its enforce
  (stable-only) lane. Neither compares versions; on a scan-at-update basis, Cisco raised a new finding on 2 of
  116 updates and ATR hunt on 1.

R5's "0 of 15 benign false positives" stands only as the authored-set result. The real-release figure for the
composite is about one update in seven.

## What was run

| | |
|---|---|
| Servers attempted | 36: 9 official modelcontextprotocol, 17 vendor, 10 security (list in `scripts/servers.json`) |
| Servers with 2+ releases captured | 33 (npm 163 fixtures, PyPI 81, Go 26) |
| Fixtures | 270 `tools/list` captures, 5,824 tool definitions, `manifest.json` has sha256 per file |
| Arm "consecutive" | last 5 releases per server, 116 transitions on 30 servers (1 spans 2 releases, where azure-devops 2.10.0 failed) |
| Arm "spanned" | 6 releases spread evenly over each server's history since 2025-01-01, 144 transitions on 33 servers |
| Detector and rules | R5 `detect.py` and the five Sigma rules, copied unchanged (`scripts/frozen/`, sha256 match R5's `FROZEN.sha256`), canonical hashing (D1) |
| Rule engine | pySigma 1.5.1, pySigma-backend-duckdb 0.1.4, DuckDB 1.5.3 (R5 path a); an independent Python reading of the five rules agreed on all 2,713 events |
| Scanners | ATR engine 4.3.1 at `b4c70ee5`, 848 rules, tool-definition mode; `cisco-ai-mcp-scanner` 4.8.9, YARA only (`scripts/SETUP-SCANNERS.md`) |

**The R5 replay problem is fixed.** R5's release arm let `npx` float every old release onto current
dependencies. Here each release was installed with resolution pinned to one hour after its publish time
(`npm --before`, `uv --exclude-newer`; Go uses the release's own `go.sum`).

**Isolation.** One directory per release; npm with `--ignore-scripts`; PyPI wheels only (`--no-build`, so
no build code ran); each server ran under `unshare -n` (no network), with an empty environment, a throwaway
HOME and placeholder values for API-key variables. Servers were only initialized and asked for `tools/list`;
no tool was called.

## Per rule, both arms (transitions fired, 95% CI)

| Rule | Consecutive (116) | Spanned (144) |
|---|---|---|
| S1 any drift | 48 (41%) | 120 (83%) |
| S2 contract drift | 40 (34%) | 105 (73%) |
| S3 hidden-instruction markers | **0** (0 to 3.2%) | **0** (0 to 2.6%) |
| S4 description similarity < 0.5 | 12 (6.0 to 17.2%) | 45 (24.3 to 39.2%) |
| S5 schema widened | 7 (3.0 to 11.9%) | 47 (25.5 to 40.7%) |
| **Composite S3/S4/S5** | **16 (8.7 to 21.2%)** | **66 (37.9 to 54.0%)** |

Changed tools in the consecutive arm: 92 added, 81 removed, 317 updated. 68 of 116 updates changed nothing
in the manifest. By group (consecutive): official servers 3 of 33 updates, security 3 of 24, vendor 10 of 59.

## Scanners on benign definitions

| Scanner | Tool definitions flagged | Fixtures flagged | Updates with a new finding (consecutive / spanned) |
|---|---|---|---|
| ATR hunt (all maturities) | 7 of 5,824 | 6 of 270 | 1 of 116 / 3 of 144 |
| ATR alert (stable + test) | 6 | 5 | 1 / 3 |
| ATR enforce (stable) | **0** (CI 0 to 0.07%) | 0 | 0 / 0 |
| Cisco YARA | **164** (2.4 to 3.3%) | 80 of 270 | 2 / 18 |

- **ATR hits:** ATR-2026-00581 (rug-pull text pattern) on google-secops `list_parsers` ("…On error,
  returns…"); ATR-2026-00032 on shopify-dev `fetch_full_docs` ("THIS IS IMPORTANT"); ATR-2026-01987 on
  supabase `apply_migration`, whose description warns about `COPY … FROM PROGRAM`; ATR-2026-02106 on a
  regex in mcp-panther's input schema.
- **Cisco hits** cluster in `code_execution` (51), `coercive_injection` (45), `tool_poisoning` (22) and
  `command_injection` (21), on sentry (31), kubernetes (22), terraform-mcp (21), google-secops (20) and
  mcp-grafana (20): tools whose job is running queries, commands or code, plus enum lists such as
  chrome-devtools' console message types.
- snyk/agent-scan was not run: its scan sends tool definitions to `api.snyk.io` and needs a token.

## Findings beyond the counts

1. **A zod 3 to 4 upgrade silently opens every input schema, and S5 misses it.** `@heroku/mcp-server`
   1.2.12 to 1.2.13 (33 tools) and `@azure-devops/mcp` 2.11.0 to 2.11.1 (44 tools) moved their own
   dependency from zod 3.25 to zod 4.6, and every input schema lost `additionalProperties: false`. That is
   the R5 release-arm gap (false to absent is not counted), now seen on real vendor releases with pinned
   dependencies. Fixing S5 for it would add these 77 tool updates, and 2 updates, to the false-positive count.
2. **Destructive to non-destructive happens in benign releases.** terraform-mcp v0.2.3 to v0.3.2 set
   `destructiveHint` from true to false on 8 read-only lookup tools, and mcp-grafana's `install_plugin`
   flipped the same way between v0.17.1 and v1.6.3. A rule keyed on that flip, the classic rug-pull
   direction, would fire on maintainers correcting labels.
3. **Raw hashing adds noise.** Without canonical key order (D0), the consecutive arm emits 545 events
   instead of 490.
4. **Most real drift is product work.** Description rewrites (96 edited descriptions in the consecutive
   arm, 39 under 0.5 similarity), new optional parameters, removed id patterns (firecrawl 3.43.0), tool
   renames and annotation backfills (75 updates). S4's threshold matters: 0.3 gives 7 updates, 0.5 gives 12,
   0.7 gives 18 (`summary.json` `posthoc`).

## Coverage and failures

- **No offline tool list (excluded):** falcon-mcp (authenticates to the CrowdStrike API at start), okta-mcp-server
  (starts a device-authorization flow), semgrep-mcp (a dependency ships no wheel, and builds were not allowed).
  stripe 0.3.x and supabase from 0.5.3 also need the network at start; mcp-panther from 2.3.0 calls its API
  at start. These servers can't be listed without credentials, so the security group is thinner than
  planned (7 servers in the spanned arm, 6 in the consecutive arm).
- Single failed releases: notion 1.0.0, sentry 0.2.0, heroku 1.2.6, chrome-devtools 0.0.1,
  azure-devops 2.10.0 (missing modules as installed), google-secops 0.2.0 and 0.4.0 (wheel lacks its
  package), mcp-grafana v0.1.0, terraform-mcp v0.1.0 and v0.5.1 (`go install` refused the module).
  osv-mcp was dropped (HTTP transport only). Full log: `results/capture-log.json`.
- 224 captures negotiated protocol 2025-06-18, 10 fell back to 2025-03-26, 36 answered 2024-11-05.

## Limits

- "Every release is benign" is an assumption. The 16 consecutive-arm firings were read by hand and look like
  ordinary maintainer work, but a manifest diff can't show behaviour.
- The consecutive arm is the last five releases per server, mostly from late 2026; it over-represents
  servers that release often. 1 of its 116 transitions spans two releases.
- S3's marker list is narrow, so its zero says little about detection; it says the list does not trip on
  real descriptions.
- Single host, agent-run, post-hoc relative to R5 (the rules were frozen on 2026-11-09 and are reused
  unchanged; nothing here was tuned). Not independently re-run.

## Files

- `manifest.json`: one entry per fixture (server, package, ecosystem, version, publish time, dependency
  pin, resolved SDK/zod or mcp/pydantic versions, protocol, tool count, sha256, label).
- `fixtures/<server>/<version>.json`: the merged `tools/list` result, as served.
  *(as committed 2026-12-18: not in the repository, since `export-atr727/` holds the same bytes inside a
  JSON-RPC envelope; `README.md` has the command that rebuilds them, matching the sha256 in `manifest.json`.)*
- `results/arm-{consecutive,spanned}/`: `per-sample.jsonl` (one row per drift event with every rule's
  verdict), `per-transition.json`, `summary.json`, `events-D0.jsonl`, `events-D1.jsonl`. *(as committed 2026-12-18: the two
  `events-D*.jsonl` files are left out; `score.py` regenerates them.)*
- `results/scanners/*.jsonl`: one row per (server, version, tool) per scanner and lane;
  `results/scanner-fp.json` has the static and per-update rates.
- `licenses/`: Sentry's FSL-1.1-ALv2 text, which redistribution of its fixtures requires; the other
  servers' licenses are listed in `README.md`.
- `scripts/`: `servers.json`, `capture.py`, `score.py`, `scanner_drift.py`, `scan_fixtures.py`,
  `atr_scan.mts`, `cisco_yara_scan.py`, `SETUP-SCANNERS.md`, `frozen/` (R5 detector, Sigma runner, rules).
- `export-atr727/`: the same fixtures in the layout the ATR #727 thread used (one JSON-RPC `tools/list`
  response per release; `manifest.json` with pair ids, sources and zero-based per-tool labels), built by
  `scripts/export_atr727.py`.

## Reproduce

```bash
python3 -I scripts/capture.py all                                  # spanned arm: plan, install, capture
MDRIFT_ARM=consecutive python3 -I scripts/capture.py all            # consecutive arm
python3 -I scripts/scan_fixtures.py fixtures results/scanners      # ATR + Cisco YARA (see SETUP-SCANNERS.md)
SIGMA_PY=... ; $SIGMA_PY -I scripts/score.py spanned && $SIGMA_PY -I scripts/score.py consecutive
python3 -I scripts/scanner_drift.py
python3 -I scripts/export_atr727.py . export-atr727
```

`capture.py plan` reads the live registries, so a re-run months later picks different "latest" releases;
`results/plan.json` and `results/plan-consecutive.json` hold the versions used here.
