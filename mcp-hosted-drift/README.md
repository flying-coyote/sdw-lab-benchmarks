# mcp-hosted-drift

*Draft. The plan is not frozen yet, and no server has been captured. Written by an AI agent (Claude) and not yet reviewed line by line by the owner.*

If a request with the client name `mcp-tools-list-reader` brought you here, this is the test it belongs to.

**We ask your server for its list of tools, and that is all.** Once a day we connect, read the list and leave. We read it a second time ten minutes later if it changed, and about once a week as a check. We don't call tools, sign in, create accounts or follow redirects. If your server refuses us three days in a row, or twice asks us to slow down, we stop.

**To opt out,** open an issue in this repository with your server's name or address. We'll take it off the list and won't contact it again.

## What it measures

Hosted MCP servers can change their tools with no release for anyone to notice. Other projects already count how often that happens. We ask three narrower questions:

- How much does the answer depend on which version number we check?
- How often do our own drift rules fire on ordinary hosted changes?
- How much apparent drift is text that differs between two reads ten minutes apart?

## Result

None yet, so there is nothing to call measured. Capture is planned for January 11 to February 7, 2027. Before that, we rebuilt Lowdown's published November 2026 counts from its public files as a check on our method: 2,251 of 5,763 servers changed, an exact match.

## What would have made it fail

The plan sets a threshold for each of five expectations before the first capture, and reports them whichever way they come out.

## Pre-registration

To be added at the freeze, with hashes of the plan, scripts, rules and server list.

## What we publish

Counts, fingerprints and short quotes. We don't publish full tool text or name the servers that trip a rule. If something looks like a real attack, we tell the owner first.

## Where the data is

The scripts are here, and the plan and results will join them. The raw tool lists and the server list stay in `_work/`, which git ignores, because the text belongs to each server's owner. We publish the list's sha256 at the freeze.

## Reproduce

- `python3 test_capture.py FIXTURES` and `python3 test_score_part_b.py PACKAGE_TEST` need only this repository.
- `python3 -I reproduce_lowdown.py OBS RADAR` rebuilds Lowdown's November 2026 counts from its public files (CC BY 4.0).

## Versions and pins

Python standard library only. The rules are R5's frozen files, reused from `../mcp-manifest-drift-20/scripts/frozen/` and checked by hash.

## Evidence tier and limits

No tier yet, because nothing is measured. The capture will read from one location with no login, and it sees the tool list only, not what a tool does.

## Corrections

None.
