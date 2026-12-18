# Scanner setup (offline, no accounts, no API keys, no LLM calls)

All installs go under `/tmp/mdrift/scanners/` (override with `MDRIFT_SCANNERS`). Scanner code is
treated as untrusted: Python runs with `-I`, runner scripts live in this `scripts/` dir, and paths are
passed as arguments.

## 1. Agent Threat Rules (ATR), engine 4.3.1

Pinned: `Agent-Threat-Rule/agent-threat-rules` commit `b4c70ee5c5b145dbcf6e13f1b1c3ca1eb99cf141`
(2026-12-17), 848 rules. Dependencies: js-yaml 4.1.0 and tsx 4.19.2 only.

```sh
git clone --depth 1 https://github.com/Agent-Threat-Rule/agent-threat-rules /tmp/src/agent-threat-rules
git -C /tmp/src/agent-threat-rules checkout b4c70ee5c5b145dbcf6e13f1b1c3ca1eb99cf141   # if HEAD moved
mkdir -p /tmp/mdrift/scanners/atr && cd /tmp/mdrift/scanners/atr
git -C /tmp/src/agent-threat-rules archive --format=tar --prefix=repo/ HEAD src rules package.json tsconfig.json | tar -x
git -C /tmp/src/agent-threat-rules rev-parse HEAD > SOURCE_COMMIT
printf '{"name":"atr-runner","private":true,"type":"module"}\n' > package.json
npm install --ignore-scripts --no-audit --no-fund js-yaml@4.1.0 tsx@4.19.2
```

`atr_scan.mts` follows the path `atr scan tools.json --json` takes for a tools/list document: one
`mcp_exchange` event per tool (`toolDefinitionToEvent`), engine built with `toolDefinitions: true`, so
rules written for a tool *call* are out of scope (hunt lane: 773 evaluated, 67 skipped by scope).
Sync evaluation only: the 20 `method: semantic` rules run only through their pattern fallback, if any.
Lanes: `hunt` = all maturities (default, `scanner-atr.jsonl`), `alert` = stable+test, `enforce` = stable.
ATR has no cross-version (diff) rule: its rug-pull rule ATR-2026-00581 is a single-snapshot text pattern.

## 2. Cisco AI Defense mcp-scanner, YARA analyzer only

Pinned: `cisco-ai-mcp-scanner==4.8.9` (yara-python 4.5.4), 11 bundled YARA rule files.

```sh
mkdir -p /tmp/mdrift/scanners/cisco && cd /tmp/mdrift/scanners/cisco
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python cisco-ai-mcp-scanner==4.8.9
```

`cisco_yara_scan.py` is the in-process equivalent of
`mcp-scanner static --tools <file> --analyzers yara` (no API or LLM analyzer is constructed).

## 3. snyk/agent-scan: not used

`snyk-agent-scan` 0.7.4 (the wheel was unpacked and read, never run). `scan` sends tool definitions to
`api.snyk.io` and needs `SNYK_TOKEN`; `inspect` is local but produces no findings; no local rule set.

## Run

```sh
python3 -I scan_fixtures.py <FIXDIR> <OUTDIR>            # all ATR lanes + Cisco YARA
python3 -I scan_fixtures.py <FIXDIR> <OUTDIR> --atr-lanes hunt --only atr
```

Outputs: `scanner-atr.jsonl`, `scanner-atr-alert.jsonl`, `scanner-atr-enforce.jsonl`,
`scanner-cisco-yara.jsonl` (one row per server/version/tool, flagged or not) and
`scanner-versions.json` (versions, commit, exact commands, skipped scanner and reason).
13 files / 173 tools take about 13 s.
