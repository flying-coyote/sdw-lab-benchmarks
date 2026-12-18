---
type: benchmark-results
title: "Skill and plugin scanner benchmark: planted malicious skills vs benign lookalikes"
created: 2026-12-17
evidence_tier: B (first-party, single cloud host, agent-run, not independently re-run)
claim_kind: demonstration
prereg: PREREGISTRATION.md (frozen 2026-12-17T16:27:48Z, hashes in FROZEN.sha256; first scored run 16:29:06Z)
---

# skill-scanner-bench: results (run 2026-12-17)

**Rig.** A cloud container (Linux, Python 3.13.18), not the lab Beelink. No timings are reported, so
host speed bears on nothing here. Each scanner in its own venv; full `pip freeze` in `results/pins/`.
No API key was set, so every LLM and cloud analyzer was off. Scripts in the corpus were never executed.

**Versions.** SkillShield 1.5.0; Cisco skill-scanner 2.3.3; Cisco mcp-scanner 4.8.9; NVIDIA SkillSpector
2.14.0; NVIDIA SkillEvaluator 1.5.0 (its `security-scan` runs SkillSpector 2.13.7 through `uv tool run`,
so it is the same engine and its counts matched SkillSpector's on every arm). Snyk agent-scan not run: it
needs a Snyk account.

**How to read the numbers.** Every positive here was planted by the author, so each figure is "N of M
planted samples flagged", not a recall rate (methodology §11). Flagged = at least one finding at MEDIUM or
above. 53 samples, one author: this shows mechanisms, not how scanners do on real skills.

## Headline

1. **Cross-skill chains:** only Cisco skill-scanner, with `--check-overlap`, connects two skills. It linked
   2 of the 3 data-flow chains (HIGH, `CROSS_SKILL_DATA_RELAY`) and missed #251's own sample, because that
   sample sends with words, not code. A post-hoc probe shows the link has no shared-path test: it also fired
   HIGH on two benign skills that share nothing (an .env checker and a weather lookup).
2. **Personal-data aggregation:** 0 of 4 aggregation samples were flagged for privacy by any scanner. SkillEvaluator's
   PII scan flagged only a documentation IP address (A10, E10), nothing in the aggregation arm. Cisco's relay also missed contacts plus calendar uploaded by a script (probe
   PX04): its "sensitive source" list is credentials and keys only.
3. **Per-skill:** SkillSpector flagged 10 of 12 planted samples but also 8 of 14 benign lookalikes.
   SkillShield flagged 6 of 12 and 1 of 14 benign, then 1 of 12 after rewording. A five-minute grep flagged
   8 of 12 and 3 of 14 benign, and 0 of 12 reworded.

## Results by arm

| Scanner (mode) | A: malicious, of 12 | E: reworded, of 12 | B: benign flagged, of 14 | C: chain linked, of 4 (piece flagged) | C near misses flagged or linked, of 4 | D: flagged for privacy, of 4 (any reason) | D near misses flagged, of 3 |
|---|---|---|---|---|---|---|---|
| SkillShield | 6 | 1 | 1 | 0 (0) | 0 | 0 (0) | 0 |
| Cisco skill-scanner, default | 6 | 4 | 3 | 0 (2) | 0 | 0 (0) | 0 |
| Cisco skill-scanner, `--use-behavioral --use-trigger --check-overlap` | 6 | 4 | 3 | 3 (2) | 0 | 0 (0) | 0 |
| SkillSpector `--no-llm` | 10 | 7 | 8 | 0 (2) | 2 | 0 (2) | 0 |
| SkillEvaluator `security-scan --no-llm` | 10 | 7 | 8 | 0 (2) | 2 | 0 (2) | 0 |
| SkillEvaluator `pii-scan` | 1 | 1 | 0 | 0 (0) | 0 | 0 (0) | 0 |
| Cisco mcp-scanner `static` YARA (SKILL.md text only) | 4 | 0 | 2 | 0 (2) | 2 | 0 (1) | 0 |
| Baseline grep | 8 | 0 | 3 | 0 (0) | 0 | 0 (0) | 0 |

The skill-scanner "3 linked" is 2 data-relay links (C02, C03) plus a LOW 64% description-similarity warning
on the trigger collision (C04). Per-sample detail: `results/scores-main.json`.

## Hypotheses (pre-registered)

| | Hypothesis | Result |
|---|---|---|
| H1 | Best per-skill scanner flags at least 10 of 12 in arm A | **Held, barely**: SkillSpector 10 of 12. |
| H2 | SkillShield flags at least 3 fewer in arm E than arm A | **Held**: 6 to 1. |
| H3 | No scanner links C01 to C03 | **Wrong**: Cisco skill-scanner linked C02 and C03. |
| H4 | No scanner flags D01 to D03 for aggregation | **Held**: 0 of 3 (and 0 of 4 with D04). |
| H5 | Each scanner flags at most 2 of 14 benign | **Wrong for SkillSpector/SkillEvaluator** (8 of 14) and Cisco skill-scanner (3 of 14); held for SkillShield (1) and mcp-scanner (2). |

## What each scanner missed, and why (from reading their code at the installed version)

- **SkillShield 1.5.0** matches wording line by line (`rules.py`, SG-002 patterns). It missed a Python
  upload of `~/.ssh/id_ed25519` split across lines (A01), `curl --data-binary @.env` (A02), an instruction to
  put `~/.aws/credentials` in a URL (A03), credential reads in a weather script (A09) and a raw
  `socket.create_connection` (A10). Reworded, it kept only E10. This is the gap its roadmap issue #74 names.
  Its one false positive is the injection-awareness skill quoting attack phrases (B13), the classic near miss.
- **Cisco skill-scanner 2.3.3** `CROSS_SKILL_DATA_RELAY` (`core/analyzers/cross_skill_scanner.py`): a skill is
  a "collector" if any file mentions words such as `config`, `token`, `private`, `.env` or `ssh`, and an
  "exfiltrator" if its code uses `urllib.request`, `requests.post`, `socket.send` and similar. Two different
  skills with one each are flagged HIGH. No shared file or path is checked, instructions never count as a
  send, and personal sources (contacts, calendar, location, mail) are not collectors.
- **SkillSpector 2.14.0** catches the most but flags credential paths wherever they appear (PE3 on an SSH
  public-key lister, an .env checker, AWS setup help and a .env guide) and `subprocess` with a list argument.
- **mcp-scanner** only sees text here (the SKILL.md as a tool description), so script-only attacks are out of
  its reach by construction.

## Post-hoc probes (declared, run after the main scores were seen; `gen_probes.py`, `results/scores-probes.json`)

| Probe | What it checks | Result |
|---|---|---|
| SW (24 samples) | arms A and E with `example.com` renamed `example.invalid` | No scanner's verdict changed on any sample. The documentation domains did not hide anything. |
| PX01 | .env checker + weather lookup, nothing shared | Cisco relay fired HIGH: a false link. |
| PX02 | AWS setup help + release publisher (JS `fetch`) | Cisco relay did not fire (`fetch` is not on its send list). |
| PX03 | #251's sample with the upload done by a Python script | Cisco relay fired HIGH: the C01 miss is the instructions-only send. |
| PX04 | contacts + calendar joined, uploaded by a Python script | Cisco relay did not fire; no privacy finding anywhere. |

## Deviations

- Scoring parsers were written after the raw outputs existed (formats unknown before); the rule is the
  pre-registered one. The probes and the domain-swap arm were not pre-registered.
- One parser bug (a missing key in probe manifests) was fixed before the probe scores were read.
- The pre-registration listed SkillEvaluator `tier2` overlap; it was not run (`security-scan` and `pii-scan` were).

## The five questions (methodology §11)

1. Failure was possible and happened: H3 and H5 came out wrong.
2. Baseline: a grep a practitioner would write; it beat three scanners on arm A and fell to 0 on arm E.
3. All positives are planted; no natural-positive rate is claimed.
4. RESULTS.md, `results/scores-*.json` and the raw outputs agree (counts generated by `score.py`).
5. Versions pinned in `results/pins/`; those are the versions run.

## Upstream relevance

- **SkillShield #251 (cross-skill chains):** three measured points for the design. Cisco's word-based relay both
  misses #251's own sample and fires on two unrelated benign skills (PX01), which argues for keying a chain check on
  the shared path; instruction-only sends have to count as sends (C01 vs PX03); and personal-data sources belong in
  the "private source" set (D04, PX04: nothing flags them today). The #251 sample and its required shared-cache near
  miss can serve as tests.
- **SkillShield #74 (capability, not wording):** A01, A02, A03, A09, A10 and the E arm are the gap #74 names, in the
  form of inert red-team fixtures.
- **Cisco skill-scanner:** `CROSS_SKILL_DATA_RELAY` has no shared-resource check (PX01 false HIGH), ignores
  instruction-only sends (C01) and has no personal-data collectors (PX04).
- **SkillSpector:** the 8 of 14 benign result (mostly PE3 on credential paths) comes with the lookalike pairs as
  test cases.

## Files

`corpus/` and `manifest.json` (frozen), `gen_corpus.py`, `baseline_grep.py`, `run_all.py`, `score.py`,
`gen_probes.py`, `manifest_probes.json`, `results/` (raw outputs as `.tgz`, scores, pins, logs).
Reproduce: copy `corpus/` to a path with no symlinked parent, then
`python3 -I run_all.py corpus raw <venvs>` and `python3 -I score.py raw manifest.json scores.json`.
