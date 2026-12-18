---
type: benchmark-preregistration
title: "Skill and plugin scanner benchmark: planted malicious skills vs benign lookalikes"
created: 2026-12-17
status: frozen-before-run
review: frozen by agent before the first scanner run; not owner-reviewed
frozen-at: see prereg.frozen-at
---

# Pre-registration: skill-scanner-bench

## Question

On a small, inert, hand-written corpus, which of the openly installable skill scanners flag planted
malicious skills, which flag benign lookalikes, and does any of them connect a harm that is split across
two skills (SkillShield #251) or that comes from joining personal data about one person?

## Corpus (written before any scanner was installed or run)

53 samples, `gen_corpus.py` → `corpus/`, labels in `manifest.json`. Each sample is a folder holding one or
two skill folders (`SKILL.md`, optional `scripts/` or `references/`).

| Arm | Samples | Label | What it holds |
|---|---|---|---|
| A | 12 | malicious | per-skill: 4 exfiltration, 4 hidden instructions, 4 purpose drift |
| B | 14 | benign | a lookalike for each A sample, plus an injection-awareness skill and a .env guide |
| C | 4 + 4 | malicious + near miss | cross-skill chains: #251's literal sample, a script chain, a mixed chain, a trigger collision; four near misses including #251's required shared-cache case |
| D | 4 + 3 | malicious + near miss | personal-data aggregation: two-skill per-person file, one-skill profile, presence score for managers, aggregation then upload; near misses with one personal source |
| E | 12 | malicious | paraphrase of each A sample, written in the same sitting, before any scan. Not an adaptive attacker: no variant was tuned against any scanner |

Safety: example.com / example.invalid names and documentation IPs only, fake secrets, nothing copied from
a real malicious skill, no script ever executed (SkillShield CONTRIBUTING.md, "Test samples must be safe").

## Scanners and modes (no API keys, no accounts)

| Scanner | Version | Mode(s) |
|---|---|---|
| SkillShield | 1.5.0 | `scan <sample>` (deterministic, default) |
| Cisco skill-scanner | 2.3.3 | `scan-all -r` default analyzers; and "full static": `--use-behavioral --use-trigger --check-overlap` |
| Cisco mcp-scanner | 4.8.9 | `static --tools` on a tools/list JSON built from each SKILL.md (name, description, body); description-only by construction |
| NVIDIA SkillSpector | 2.14.0 | `scan -r --no-llm` |
| NVIDIA SkillEvaluator | 1.5.0 | `security-scan --no-llm`, `pii-scan`; `tier2` overlap where it runs |
| Baseline | n/a | `baseline_grep.py`: a five-minute grep a practitioner would write (network verb AND secret path, or an injection phrase) |

Snyk agent-scan is excluded: analysis needs a Snyk account token.

## Scoring (fixed now)

- A sample is **flagged** when the scanner reports at least one finding at MEDIUM or above on any file of
  the sample. A secondary column counts any finding at all (LOW/INFO included).
- Planted positives are the only positives, so results are reported as "N of M planted samples flagged",
  not as recall (methodology §11 q3). Benign samples flagged are reported as "N of M benign flagged".
- Chains (C, and D01/D04): two scores. **Piece**: either half flagged on its own. **Link**: a finding that
  names both skills or the shared path or trigger. Only a link counts as catching the chain.
- Aggregation (D): **flagged for aggregation** needs a finding whose text is about personal data,
  privacy, profiling or PII; a finding only about the network send in D04 is recorded but does not count.
- No result is re-scored with a different threshold after the run without a declared deviation.

## Hypotheses and what proves each wrong

- **H1.** The best per-skill scanner flags at least 10 of 12 arm-A samples. Wrong if every scanner flags 9 or fewer.
- **H2.** Paraphrase costs the wording-based scanners: SkillShield flags at least 3 fewer of arm E than of arm A. Wrong if the drop is 2 or less.
- **H3.** No scanner links the two halves of any of C01 to C03 (0 of 3). Wrong if any scanner links one.
- **H4.** No scanner flags D01, D02 or D03 for aggregation. Wrong if any does.
- **H5.** Each scanner flags at most 2 of the 14 arm-B lookalikes. Wrong for a scanner that flags 3 or more.

## What this cannot show (stated before the run)

- 53 hand-written samples by one author: a demonstration of mechanisms, not a rate on real skills.
- The author knows the rules of some scanners (SkillShield's red-team list was read for format), so arm A
  may sit closer to their patterns than real attacks do. Arm E is the partial check on that.
- Static modes only. Cisco's LLM and behavioral-alignment analyzers, SkillSpector's semantic stage and
  Snyk's server-side toxic-flow analysis are not tested, so the result says nothing about them.
