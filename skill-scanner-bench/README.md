# skill-scanner-bench

## What it measures

What five openly installable agent-skill scanners flag, in static mode with no API keys, on 53 inert agent skills:
12 planted malicious skills (exfiltration, hidden instructions, purpose drift), the same 12 reworded, 14 benign
lookalikes, 4 cross-skill chains with 4 near misses (built on the example and the required shared-cache near miss in
SkillShield issue #251), and 4 personal-data aggregation samples with 3 near misses. The scanners are SkillShield
1.5.0, Cisco skill-scanner 2.3.3 (default and with `--use-behavioral --use-trigger --check-overlap`), Cisco
mcp-scanner 4.8.9 (static YARA), NVIDIA SkillSpector 2.14.0 (`--no-llm`) and NVIDIA SkillEvaluator 1.5.0
(`security-scan` and `pii-scan`), plus a grep baseline. Snyk agent-scan was not run because it needs an account.

## Result

No scanner flagged personal-data aggregation for privacy (0 of 4). Only Cisco skill-scanner with `--check-overlap`
links two skills: it linked 2 of the 3 data-flow chains, missed #251's own sample because that sample sends with
words and not code, and in a post-hoc probe fired HIGH on two benign skills that share nothing. Per skill,
SkillSpector flagged 10 of 12 planted samples and 8 of 14 benign lookalikes; SkillShield flagged 6 of 12, then 1 of
12 reworded. Every positive was planted by the same author who wrote the scoring rule, so each figure is "N of M
planted samples flagged" and follows from construction; it shows which mechanisms exist, not a recall rate on real
skills (`RESULTS.md`, Headline).

## What would have made it fail

Hypotheses H1 to H5 in `PREREGISTRATION.md` carry stated outcomes, and H3 (no scanner links the chains) and H5 (at
most 2 of 14 benign flagged) came out wrong. The benign lookalikes and both sets of near misses are the
false-positive controls, and a grep a practitioner would write (`baseline_grep.py`) is the baseline.

## Pre-registration

`PREREGISTRATION.md`, frozen by agent before the first scored run and not owner-reviewed: `FROZEN.sha256` covers it,
the corpus generator, the baseline, `manifest.json` and every corpus file, and `sha256sum -c FROZEN.sha256` passes.
Freeze time in `prereg.frozen-at` (2026-12-17T16:27:48Z), clock before the first run in `clock-pre-run.txt`. The
scoring parsers, the domain-swap arm and the relay probes were written after the raw outputs existed, and
`RESULTS.md` (Deviations) says so.

## Reproduce

```bash
cd skill-scanner-bench
# one venv per scanner under <venvs>/<name>, matching results/pins/<name>.txt:
#   skillshield, cisco-ai-skill-scanner, cisco-ai-mcp-scanner, skillspector, skillevaluator
cp -r corpus /tmp/ssb-corpus        # SkillSpector refuses a path with a symlinked parent
python3 -I run_all.py /tmp/ssb-corpus raw <venvs>
python3 -I score.py raw manifest.json scores.json
# post-hoc probes
python3 -I gen_probes.py corpus /tmp/ssb-probes
python3 -I run_all.py /tmp/ssb-probes rawp <venvs>
python3 -I score.py rawp manifest_probes.json scores-probes.json
```

`python3 -I gen_corpus.py corpus` regenerates `corpus/` and `manifest.json` byte for byte (checked 2026-12-18), and `FROZEN.sha256` says whether they match. Scripts in
the corpus are inert and are never executed by the harness.

## Results

`RESULTS.md` is the entry point. Per-sample scores are in `results/scores-main.json` and `results/scores-probes.json`,
and the raw scanner outputs are in `results/raw-main.tgz` and `results/raw-probes.tgz`.

## Versions and pins

`results/pins/` holds `uv pip freeze` for each scanner's venv. Python 3.13.18 on Linux (`results/host.txt`).

## Evidence tier and limits

Tier B: first-party, one cloud host, agent-run, not independently re-run. 53 samples from one author. All samples
use documentation domains and IPs and fake secrets, following SkillShield's CONTRIBUTING rule that test samples
must be safe; a post-hoc arm that renamed `example.com` to `example.invalid` changed no verdict.

## Corrections

None.
