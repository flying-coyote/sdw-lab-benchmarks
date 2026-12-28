---
type: benchmark-preregistration
title: "How often hosted MCP servers change tools with no version change, and how often the R5 drift rules fire on it"
created: 2026-12-27
status: DRAFT, not frozen
frozen-at: not yet
---

# Pre-registration: tool changes on hosted MCP servers

Written by an AI agent (Claude) before any server was contacted. {{REVIEW}}
`PREREGISTRATION.sha256` lists the hash of this file, the scripts, the settings and the rules. A later change goes under a dated heading at the end, not into the text above it, and `RESULTS.md` declares every deviation.

## Question

A team that approves a hosted MCP server is approving the tools it saw that day. The server can change them later without anyone installing a release. Other projects already count how often that happens. We ask:

- **Q1, silent change:** of the hosted servers that change their tools, how many do so at least once with no version change?
- **Q2, which version:** how far does that answer move between the version the server reports and the version in the registry?
- **Q3, our rules:** how often do R5's frozen drift rules fire on ordinary hosted changes?
- **Q4, noise:** how much apparent drift is text that differs between two reads ten minutes apart?

## What we knew beforehand

Q1 and Q2 are not blind. Lowdown's November 2026 report is public: 2,251 of 5,763 servers changed, and 1,243 of 1,688 changes that followed a quiet week kept the same server version. We rebuilt those counts from its public files. We have not looked at version results for any later day, or run the Part A scorer on real files without `--check`, which hides them.

We also used November's fingerprints to choose the schedule (`cadence_check.py`). Q3 has not been measured on hosted servers by us. For Q4, we knew that about half of November's day-to-day changes had changed again by the next daily read.

## Expectations

| | We expect | Wrong if | Judged on |
|---|---|---|---|
| H1 | More than half of changed servers change at least once with the reported version unchanged | Half or fewer | Part A |
| H2 | The two version definitions give shares at least 10 points apart | Less than 10 points | Part A |
| H3 | The combined rule (S3, S4 or S5) fires on 18 to 48% of servers' first single changes | Outside that range | Part B, random group |
| H4 | At least 10% of changed servers also differ between two reads ten minutes apart | Less than 10% | Part B, random group |
| H5 | The hidden-instruction rule (S3) fires on nothing | Any hit | Part B, random group |

- **H1:** half is the point where a version check misses more than it catches.
- **H2:** a smaller gap would not change what we would tell a security team.
- **H3:** in packages the rule fired on 16 of the 48 updates that changed anything, or 33%. We allow 15 points either way.
- **H4:** this is a guess. Below 10%, noise would barely move the headline.
- **H5:** it fired on 0 of 116 package updates. Each hit is read by hand.

We report each one whichever way it comes out.

## Part A: the public record

- **Data:** Lowdown's daily scanner files (CC BY 4.0), fixed sample only, January 11 to February 7, 2027, plus one day to confirm the last changes. We check each file against Lowdown's published hash.
- **Settled change:** a new fingerprint seen on two daily reads in a row, with no missing day around it.
- **Silent by server version:** the version the server reports is identical before and after.
- **Silent by registry version:** no new registry version from the read before the change to the read after it, because publishing can lag.
- **Unit:** servers, not changes, so one busy server can't dominate.
- **Scorer:** `score_part_a.py`.

## Part B: our own reads

**Servers.** {{GROUPS}} The list stays private, and `settings.json` holds its sha256: `{{SERVERS}}`.

- **Random group:** from Lowdown's fixed sample, servers that listed their tools without a login on every day Lowdown tried them from {{FILES}}, with at most two untried days. We order names by a hash with a fixed seed and take one per web host, site and publisher.
- **Well-known group:** official servers from recognized companies that list tools without a login, one per company, chosen by Claude. We left out companies whose terms bar this kind of reading.
- The two groups are never pooled.

**Reads.** Five, on January 11, 18 and 25 and February 1 and 8, 2027. A read can run up to two days late. Each asks for the tool list only. We read a second time ten minutes later when the list differs from the last good one, and once per server during the test as a control.

**Definitions.**

- **Change:** a tool is added or removed, or its description, input schema, output schema or behavior labels differ. Reordering doesn't count.
- **Settled:** the second read matches the new list. Anything else is reported as unstable or flipped back, and kept out of the change rate.
- **Single:** a settled change where Lowdown's daily files show exactly one change between our two reads. With two or more of those days missing, it is unknown and H3 leaves it out.
- **Gap:** a change across more than one week, after a missed read. Counted separately.

**Rules.** The detector and five rules frozen in `../mcp-manifest-drift-20/scripts/frozen/`, unchanged. The detector fails on true/false schemas, so each tool is compared on its own and those are counted as unscored. It also misses a schema that drops its ban on extra inputs, and we report that count separately. Hits are read by hand as plain text.

**Scorer:** `score_part_b.py`. No AI model reads tool text during scoring.

## When a read or the run doesn't count

- A timeout or server error gets one more try 30 minutes later, then counts as a missed read.
- We don't try to get past a login, a payment or a refusal. After two in a row we stop contacting that server, and also after it asks us twice to slow down.
- If more than 20% of servers fail on one read, we treat it as our own outage and leave that read out.
- With fewer than 4 good reads of 5, Part B is void and we say so.
- Servers that drop out are not replaced. Owners who ask to be left out are.

## Limits

- We read from one location with no login. A signed-in user, or a caller from another network, may see different tools.
- Only the tool list is visible. A server can change what a tool does and leave the list alone.
- H3 leaves out most of the servers that change constantly, because a week of theirs rarely holds a single change. In a November replay, about 58 of every 200 servers had a usable single change, which gives a margin of about 12 points.
- Choosing servers that were steady for two weeks leans toward stable ones.
- We assume changes are ordinary. Reading the hits by hand can catch an obvious attack, not rule one out.
- Lowdown's sample caps servers per host and doesn't represent the whole registry.
- Four weeks may not represent a year.

## Stop rule and cost

One pass. No rule, threshold or server list changes after the first read, and we don't extend the run because of what we see. Anything added later is labeled exploratory. Cost: $0, on the lab PC.

## What we publish

Counts, fingerprints and short quotes. We don't publish full tool text or name the servers that trip a rule. If something looks like a real attack, the owner of this repository sees it first, and we tell the server's owner before saying anything in public.
