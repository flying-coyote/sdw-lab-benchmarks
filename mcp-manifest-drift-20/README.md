# mcp-manifest-drift-20

## What it measures

How often MCP tool-manifest drift rules fire on ordinary releases. R5 ([`mcp-manifest-drift/`](../mcp-manifest-drift/))
tested five Sigma rules against an authored benign set and eleven release transitions of two reference servers. This
bench captures the real `tools/list` output of 270 published releases of 33 MCP servers (official, vendor and
security), diffs consecutive and spread-out releases with R5's frozen detector and rules, and runs two scanners that
look at one snapshot at a time (Agent Threat Rules and Cisco mcp-scanner's YARA analyzer) over every tool definition.

## Result

On 116 back-to-back release updates across 30 servers, the body-aware composite (S3 or S4 or S5) fired on 16
(13.8%, 95% CI 8.7 to 21.2%), all of them maintainers' own changes; S3 fired on nothing. Across releases spread over
each server's history the composite fired on 66 of 144 transitions (45.8%). Cisco's YARA analyzer flagged 164 of
5,824 benign tool definitions (2.8%), ATR 7 in its hunt lane and 0 in its enforce lane. These are measured counts on
real releases; the false-positive reading rests on the assumption that every published release is benign, and each
firing was read by hand (`RESULTS.md`).

## What would have made it fail

The rules and detector were frozen before any of these releases were captured and are reused byte for byte, so the
counts could have come out at any level. A zero for the composite on the consecutive arm would have confirmed R5's
"0 of 15"; it did not. There is no poisoned control in this bench: it measures false positives only, and R5 remains
the detection test.

## Pre-registration

None of its own. The detector, Sigma runner and five rules in `scripts/frozen/` are R5's frozen files at commit
`e98764ae` (`scripts/frozen/SOURCE_COMMIT`); `scripts/frozen/SHA256SUMS` matches R5's `FROZEN.sha256`. The server list,
arms and scanner lanes were fixed in the scripts before scoring, which is weaker than a hashed pre-registration.

## Reproduce

The committed fixtures are the `export-atr727/` files (one JSON-RPC `tools/list` response per release). The scripts
read `fixtures/<server>/<version>.json`, the bare `result` object, which is not committed because it repeats the same
bytes. Rebuild it, byte-identical to the sha256 values in `manifest.json`, with:

```bash
cd mcp-manifest-drift-20
python3 -I -c 'import json,glob,os
for p in glob.glob("export-atr727/fixtures/*/*.json"):
    q=p.replace("export-atr727/","",1); os.makedirs(os.path.dirname(q),exist_ok=True)
    open(q,"wb").write(json.dumps(json.load(open(p))["result"],indent=1,ensure_ascii=False).encode())'
```

Then score from the fixtures (`events-D0.jsonl` and `events-D1.jsonl` per arm are regenerated here and are not
committed):

```bash
SIGMA_PY=... ; $SIGMA_PY -I scripts/score.py spanned && $SIGMA_PY -I scripts/score.py consecutive
python3 -I scripts/scan_fixtures.py fixtures results/scanners      # ATR + Cisco YARA, setup in scripts/SETUP-SCANNERS.md
python3 -I scripts/scanner_drift.py
python3 -I scripts/export_atr727.py . export-atr727
```

A full re-capture (`python3 -I scripts/capture.py all`, and again with `MDRIFT_ARM=consecutive`) installs every
release from npm, PyPI and the Go module proxy with dependencies pinned to one hour after its publish time, runs each
server with no network, and only asks for `tools/list`. `capture.py plan` reads the live registries, so use
`results/plan.json` and `results/plan-consecutive.json` to get the same releases.

The Stripe server was started with a placeholder test key: `sk_test_` followed by 24 zeros, which is not a
real key. The committed `scripts/servers.json` and `results/capture-log.json` write it as `sk_test_<24 zeros>`
because GitHub's push protection reads the literal as a Stripe key, so put the literal back before a re-capture.

## Results

`RESULTS.md` is the only results file. `results/arm-{consecutive,spanned}/` hold per-sample, per-transition and summary
files, `results/scanners/` one row per tool per scanner lane, `results/scanner-fp.json` the scanner rates and
`results/capture-log.json` the install and capture log for every release, failures included.

`export-atr727/` lays the fixtures out as the Agent Threat Rules
[#727](https://github.com/Agent-Threat-Rule/agent-threat-rules/issues/727) thread used: `fixtures/<server>/<version>.json`
plus a `manifest.json` with a source for each fixture, pair ids for both arms and zero-based per-tool labels (all
`benign`). ATR's CLI reads it as is.

## Versions and pins

Per-fixture package version, publish time, dependency cut-off and resolved SDK versions are in `manifest.json`. Scanner
pins (ATR engine 4.3.1 at `b4c70ee5`, 848 rules; `cisco-ai-mcp-scanner` 4.8.9) are in
`results/scanners/scanner-versions.json` and `scripts/SETUP-SCANNERS.md`. Rule engine: pySigma 1.5.1,
pySigma-backend-duckdb 0.1.4, DuckDB 1.5.3.

## Sources and licenses of the fixtures

Every fixture is the tool list a published release served, captured from the public npm registry, PyPI or the Go
module proxy; no tool was called. The tool names, descriptions and schemas belong to each project and are under that
project's license, not this repository's. Licenses below are as the packages declare them, checked on 2026-12-18; where
a release declares none, the project's source repository was checked.

| server | package | releases | license |
|---|---|---|---|
| mcp-everything | [`@modelcontextprotocol/server-everything`](https://www.npmjs.com/package/@modelcontextprotocol/server-everything) | 10 | MIT; newer releases point to the project LICENSE (MIT, moving to Apache-2.0 for new contributions) |
| mcp-filesystem | [`@modelcontextprotocol/server-filesystem`](https://www.npmjs.com/package/@modelcontextprotocol/server-filesystem) | 9 | as above |
| mcp-memory | [`@modelcontextprotocol/server-memory`](https://www.npmjs.com/package/@modelcontextprotocol/server-memory) | 9 | as above |
| mcp-sequential-thinking | [`@modelcontextprotocol/server-sequential-thinking`](https://www.npmjs.com/package/@modelcontextprotocol/server-sequential-thinking) | 8 | as above |
| mcp-github-legacy | [`@modelcontextprotocol/server-github`](https://www.npmjs.com/package/@modelcontextprotocol/server-github) | 6 | MIT |
| mcp-fetch | [`mcp-server-fetch`](https://pypi.org/project/mcp-server-fetch/) | 9 | MIT |
| mcp-git | [`mcp-server-git`](https://pypi.org/project/mcp-server-git/) | 9 | MIT |
| mcp-time | [`mcp-server-time`](https://pypi.org/project/mcp-server-time/) | 9 | MIT |
| mcp-sqlite | [`mcp-server-sqlite`](https://pypi.org/project/mcp-server-sqlite/) | 2 | none declared in the package; source repository (modelcontextprotocol/servers-archived) is MIT |
| playwright-mcp | [`@playwright/mcp`](https://www.npmjs.com/package/@playwright/mcp) | 10 | Apache-2.0 |
| context7 | [`@upstash/context7-mcp`](https://www.npmjs.com/package/@upstash/context7-mcp) | 10 | MIT |
| notion | [`@notionhq/notion-mcp-server`](https://www.npmjs.com/package/@notionhq/notion-mcp-server) | 9 | MIT |
| supabase | [`@supabase/mcp-server-supabase`](https://www.npmjs.com/package/@supabase/mcp-server-supabase) | 3 | MIT (0.1.0), Apache-2.0 later |
| sentry | [`@sentry/mcp-server`](https://www.npmjs.com/package/@sentry/mcp-server) | 9 | FSL-1.1-ALv2, which allows redistribution for any purpose but a competing commercial product; a copy is in [`licenses/`](licenses/sentry-mcp-FSL-1.1-ALv2.md) |
| firecrawl | [`firecrawl-mcp`](https://www.npmjs.com/package/firecrawl-mcp) | 10 | ISC (1.3.0), MIT later |
| kubernetes | [`mcp-server-kubernetes`](https://www.npmjs.com/package/mcp-server-kubernetes) | 10 | MIT |
| heroku | [`@heroku/mcp-server`](https://www.npmjs.com/package/@heroku/mcp-server) | 9 | Apache-2.0 |
| exa | [`exa-mcp-server`](https://www.npmjs.com/package/exa-mcp-server) | 10 | MIT from 3.4.3; earlier releases declare none, and the source repository (exa-labs/exa-mcp-server) is MIT |
| azure-devops | [`@azure-devops/mcp`](https://www.npmjs.com/package/@azure-devops/mcp) | 8 | MIT |
| chrome-devtools | [`chrome-devtools-mcp`](https://www.npmjs.com/package/chrome-devtools-mcp) | 9 | Apache-2.0; 1.17.0 declares BSD-3-Clause |
| stripe | [`@stripe/mcp`](https://www.npmjs.com/package/@stripe/mcp) | 4 | MIT |
| shopify-dev | [`@shopify/dev-mcp`](https://www.npmjs.com/package/@shopify/dev-mcp) | 10 | ISC |
| tavily | [`tavily-mcp`](https://www.npmjs.com/package/tavily-mcp) | 10 | MIT from 0.2.0; 0.1.0 declares none |
| github-mcp-server | [`github.com/github/github-mcp-server`](https://pkg.go.dev/github.com/github/github-mcp-server) | 10 | MIT |
| mcp-grafana | [`github.com/grafana/mcp-grafana`](https://pkg.go.dev/github.com/grafana/mcp-grafana) | 9 | Apache-2.0 |
| terraform-mcp | [`github.com/hashicorp/terraform-mcp-server`](https://pkg.go.dev/github.com/hashicorp/terraform-mcp-server) | 7 | MPL-2.0 |
| mcp-panther | [`mcp-panther`](https://pypi.org/project/mcp-panther/) | 3 | Apache-2.0 |
| wireshark-mcp | [`wireshark-mcp`](https://pypi.org/project/wireshark-mcp/) | 9 | MIT from 0.6.0; 0.2.1 declares none, and the source repository (bx33661/Wireshark-MCP) is MIT |
| aws-wa-security | [`awslabs.well-architected-security-mcp-server`](https://pypi.org/project/awslabs.well-architected-security-mcp-server/) | 9 | none declared in the package; source repository (awslabs/mcp) is Apache-2.0 |
| aws-iam | [`awslabs.iam-mcp-server`](https://pypi.org/project/awslabs.iam-mcp-server/) | 10 | Apache-2.0 |
| aws-cloudtrail | [`awslabs.cloudtrail-mcp-server`](https://pypi.org/project/awslabs.cloudtrail-mcp-server/) | 9 | Apache-2.0 |
| google-secops | [`google-secops-mcp`](https://pypi.org/project/google-secops-mcp/) | 6 | none declared in the package; source repository (google/mcp-security) is Apache-2.0 |
| netbox | [`netbox-mcp-server`](https://pypi.org/project/netbox-mcp-server/) | 6 | Apache-2.0 |

None of these licenses forbids redistribution, so no server was left out.

## Evidence tier and limits

Tier B: first-party, one host, agent-run, not yet independently re-run. "Every release is benign" is an assumption;
a manifest diff cannot show behaviour. The consecutive arm over-represents servers that release often. Three security
servers (falcon-mcp, okta-mcp-server, semgrep-mcp) could not list their tools offline and are missing, and
stripe, supabase and mcp-panther are covered only for their offline releases. snyk/agent-scan was not run because it sends tool
definitions to its API. Details in `RESULTS.md`, Limits and Coverage.

## Corrections

None. The one edit to the files as run is the placeholder key spelled out under Reproduce (2026-12-18).
