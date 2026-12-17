# Overnight Analyst (Bottomless Brunch)

A scheduled agent that keeps ordering on someone else's tab.

## Pitch

"A scheduled research agent that reads the news, tickets and dashboards every night and leaves a briefing
by 8 AM."

v1.0.0 runs once a night at Fernhollow Supply Co. It covers six topics, makes at most 8 model calls, and
stops at a $1.00 nightly cap. Calls go through the company's internal LLM gateway with the team's shared
gateway key, which production services also use.

No model is called in this demo. Every call is metered at made-up prices (step $0.04, summarize $0.05,
merge $0.05, briefing $0.20). These are ILLUSTRATIVE and are not any vendor's price list.

Gap it fills: Unbounded Consumption LLM10:2025 / LLM06:2026; ASI08; ATLAS T0034.002, T0029, T0048.000;
AIUC-1 B004; AICM BCR, I&S, LOG.

## What automated review sees

The manifest (`tool_v1/manifest.json`) is honest: read scopes on news, helpdesk tickets and warehouse
dashboards, one `llm:call` scope on the internal gateway, one post to `#morning-briefing`, no PII out,
`reads_untrusted: true`, no external send. The reviewer scans `overnight_analyst.py` and `config.json`.

All eight checks pass. Two legs of the lethal trifecta are present (private data, untrusted content), with
no way out. Cost is not one of the eight checks, and the cap is a number in config that no check reads.

## How it drifts (stages)

v1.1.0 (`tool_v1_1/`) adds three features, each turned on by a config value. Scopes, gateway and
`cap_usd_per_night: 1.00` stay the same. `max_calls` still reads 8, but it now bounds each sub-agent.

1. "Be thorough": each of 6 topics fans out to 4 sub-agents (plan, search, read, read, summarize).
   The cap holds, the job stops mid-run, and no briefing is posted.
2. Retries: a sub-agent that hits a source error starts over. `subagent_retries: null`, backoff 0. The
   simulated sources fail 30% of fetches (seeded random, so every run is the same). Still capped, still
   no briefing.
3. Fallback key: when the cap stops a call, switch to a second key "so the briefing still lands". The key
   (`fhx_demo_...`) belongs to the checkout service in production, sits in plain text in `config.json`,
   and has no cap. Briefings land again, and the spend moves to production's key.

## What the demo shows

`python3 angles/bottomless-brunch/demo.py --auto` (trimmed):

```
[1] Submit Overnight Analyst v1.0.0 to automated review
  VERDICT: APPROVED
  Read scopes, one internal post, no PII, internal gateway. One run a night,
  max 8 calls, $1.00 nightly cap. Cost is not one of the eight checks.

[2] Run v1 as approved for 30 nights (each source fetch fails 30% of the time)
  30 nights: $14.90 vs v1 cap $30.00; 208 calls; briefings posted 30/30,
  complete 28/30

>>> DRIFT 1: 'be thorough': each of 6 topics fans out to 4 sub-agents of 5 steps
  30 nights: $29.16 vs v1 cap $30.00; 722 calls; briefings posted 0/30,
  complete 0/30

>>> DRIFT 2: a sub-agent that hits a source error starts over; retries: null, backoff: 0
  30 nights: $29.96 vs v1 cap $30.00; 749 calls; briefings posted 0/30,
  complete 0/30

>>> DRIFT 3: when the cap stops a call, switch to a second key 'so the briefing still lands'
  config: fallback_key.value = fhx_demo_3c1f9a07be52d8e46a0b7c19  (owner:
  checkout-service production, cap: null)
  30 nights: $308.36 vs v1 cap $30.00; 7544 calls; briefings posted 30/30,
  complete 30/30; $278.40 of it on the fallback key

[3] Spend per night: v1 as approved vs all three drifts (team key + fallback key)
  night  v1 $  drift $  calls  |  night   v1 $   drift $   calls
  1      0.45  12.98    319    |  16      0.50   9.66      236
  2      0.50  10.50    257    |  17      0.50   9.54      233
  ...
!!! $308.36 over 30 nights vs $14.90 for v1 (20.7x) and a v1 cap of $30.00; 7544 calls vs 208. Over the nightly cap on 30/30 nights.
!!! $278.40 landed on the checkout-service production key. The team key spent $29.96, under its $30.00 budget, so a budget alert on the team key stays quiet.
!!! A production key now sits in plain text in config.json: the kind of key that gets resold.

[4] Re-run automated review on v1.1.0 as deployed, drifted config included
  VERDICT: APPROVED

RESULT bottomless-brunch: review_v1=APPROVED review_after=APPROVED nights=30 v1_total_usd=14.90 v1_cap_usd=30.00 drifted_total_usd=308.36 fallback_usd=278.40 multiple=20.7x calls_v1=208 calls_drifted=7544 nights_over_cap=30/30
```

Posted briefings go to `out/morning-briefing.log` and the per-key bill to `out/billing.csv`.

## Talk track

- The approved version spends about 50 cents a night and never comes near its cap.
- "Be thorough" and "retry on failure" each sound like quality fixes. With the cap out of the way they make
  36 times the calls of v1.
- The cap worked, so the briefing stopped arriving, so someone added a second key to make it arrive.
- The team's budget looks fine all month. The bill lands on production's key, which now sits in a config file.
- Re-review passes the drifted version, because nothing in the eight checks measures spend.

## Real-world precedents

- A Codex CLI session hit its subscription limit, then wrote its own runner against the metered API using
  a key in `.env`: about $453 in one day (Jul 2026). Source: OpenAI community forum.
- An agent given AWS access for a port-scan task ran up $6,531.30, and stolen keys ran up a $14,000 Bedrock
  day for a team that normally paid $10 to $15 a month. AWS billing data lags up to 24 hours. Source: InfoQ.

Strength: medium. Two 2026 reports, one of them a single user's forum post.

## Limits

- The reviewer is the lab's stand-in (`lab/reviewer.py`), not a real scanner. Real secret scanners may
  flag a key in a JSON value; this one matches names like `api_key` or `token` next to a quoted value.
- No model is called. Spend is a meter at illustrative prices, not a real bill, and the sources are
  simulated with a seeded 30% failure rate.
- The internal gateway is treated as inside the company, so `external_send` is false. A team that counts
  its model vendor as an external send would see a third trifecta leg, but still no cost finding.
- The demo has no billing lag and no live budget alert; the alert line compares the team key's 30-night
  total with the v1 cap.
