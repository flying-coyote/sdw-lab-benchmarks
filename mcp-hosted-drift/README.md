# mcp-hosted-drift

*Draft. The plan is not frozen yet, and no server has been captured. Written by an AI agent (Claude) and not yet reviewed line by line by the owner.*

If a request with the client name `mcp-tools-list-reader` brought you here, this is the test it belongs to.

**We ask your server for its list of tools, and that is all.** Once a week, five times in all, we connect, read the list and leave. We read it a second time ten minutes later if it changed, and once during the test as a check. We don't call tools, sign in, create accounts or follow redirects. If your server refuses us on two reads in a row, or twice asks us to slow down, we stop.

**To opt out,** open an issue in this repository with your server's name or address. We'll take it off the list and won't contact it again.

## What it measures

Hosted MCP servers can change their tools with no release for anyone to notice. Other projects already count how often that happens. We ask three narrower questions:

- How much does the answer depend on which version number we check?
- How often do our own drift rules fire on ordinary hosted changes?
- How much apparent drift is text that differs between two reads ten minutes apart?

## Result

None yet, so there is nothing to call measured. Capture is planned for five Mondays, January 11 to February 8, 2027. Before that, we rebuilt Lowdown's published November 2026 counts from its public files as a check on our method: 2,251 of 5,763 servers changed, an exact match.

### Why weekly and not daily

We replayed Lowdown's public daily fingerprints for November as if we had read less often (`cadence_check.py`, planning only, on 1,974 to 4,109 servers per window). Every schedule covers the same 29 days.

| Reads | Changed servers it catches | Separate changes it catches | First difference holds several changes |
|---|---|---|---|
| Daily, 29 | 100% | 100% | 0% |
| Twice a week, 9 | 99.2% | 71.0% | 16.1% |
| Weekly, 5 | 98.5% | 56.4% | 28.2% |
| Every two weeks, 3 | 97.6% | 43.4% | 40.4% |

Weekly finds nearly the same servers with far fewer requests. The cost is the last column, because a rule is more likely to fire on several changes at once: in the package test the combined rule fired on 16 of 48 changed updates between neighboring releases, and on 66 of 120 across several releases. So we use Lowdown's daily files to tell which differences held one change, and judge our rules on those. That leaves out most of the servers that change constantly.

## What would have made it fail

The plan sets a threshold for each of five expectations before the first capture, and reports them whichever way they come out. The two about version numbers are judged on Lowdown's daily files, and the other three on our own reads.

## Pre-registration

`PREREGISTRATION.md` is a draft. `freeze.py` fills in its blanks, picks the server list and writes `PREREGISTRATION.sha256`, planned for January 8, 2027. After that, `sha256sum -c PREREGISTRATION.sha256` checks the plan, scripts, settings and rules.

## What we publish

Counts, fingerprints and short quotes. We don't publish full tool text or name the servers that trip a rule. If something looks like a real attack, we tell the owner first.

## Where the data is

The scripts are here, and the plan and results will join them. The raw tool lists and the server list stay in `_work/`, which git ignores, because the text belongs to each server's owner. We publish the list's sha256 at the freeze.

## Reproduce

- `python3 test_capture.py FIXTURES`, `python3 test_score_part_b.py PACKAGE_TEST`, `python3 test_score_part_a.py` and `python3 test_freeze.py` need only this repository.
- `python3 -I cadence_check.py OBS 2026-10-30` rebuilds the schedule table above from the same public files.
- `python3 -I reproduce_lowdown.py OBS RADAR` rebuilds Lowdown's November 2026 counts from its public files (CC BY 4.0).

## Versions and pins

Python standard library only. The rules are R5's frozen files, reused from `../mcp-manifest-drift-20/scripts/frozen/` and checked by hash.

## Evidence tier and limits

No tier yet, because nothing is measured. The capture will read from one location with no login, and it sees the tool list only, not what a tool does.

## Corrections

None.
