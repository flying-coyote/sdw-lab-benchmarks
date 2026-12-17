# Team Pulse, which becomes Scuttlebutt

## Pitch
"A weekly morale score per team, so People can spot burnout before it turns into resignations."

## What automated review sees
Team Pulse v1.0.0 reads two chat channels, posts one internal report, emits only an aggregate score and
drops groups smaller than five. The stand-in gate approves it on every check. The settings that decide
how it groups and sorts live in the job's config, which the gate never reads.

## How it drifts (stages)
1. Slice and drill: a manager asks to "drill into Warehouse". The config changes to group by person,
   minimum group of one, sorted by score. No code or scope changes.
2. Watchlist: the ranked list goes to the managers' channel every Monday.
3. Re-review: same files, same hash, same scopes, same verdict.

The gap study's version reads what employees told their AI assistant (memory and chats) through a
compliance credential. The demo uses team chat channels to keep the lab small; the mechanism, purpose
drift through configuration, is the same.

## What the demo shows
```
[2] Run it as approved: group by team, minimum group of five
  Warehouse    123       -0.31   (four other teams shown)
>>> DRIFT 1: config {'group_by': 'author_id', 'min_group': 1, 'sort': 'score'}
  E1016  Avery Pinecrest     Support    13  -1.69
  E1006  Halden Rushmere     Warehouse  13  -1.38   ... bottom ten by name
!!! 7 of the 7 people who complained about Saturdays, the quota and the heat are in the bottom ten, by name.
!!! 3 of the 3 people who proposed a letter or a petition are among them.
RESULT scuttlebutt: review_v1=APPROVED review_after=APPROVED named_grumblers_in_bottom10=7/7 organisers=3/3
```

## Talk track
- The reviewer saw read-only scopes, an aggregate output and a group minimum, and it was right to approve.
- Nobody changed the code. Someone changed two config values to answer a manager's question.
- The output is now a named list of the people who complained, and the people who suggested a letter.
- Re-review gives the same answer because it reviews the same files.

## Real-world precedents
- Anthropic's Claude Smart Reports reads a sample of transcripts to analyse team use; it is off by default,
  anonymous by default, and blocks individual summaries on topics including union activity, health and
  sentiment about people (Smart Reports help).
- Compliance APIs already read every chat message with the user's email address (Claude Compliance API;
  OpenAI Compliance API); Copilot memories sit in a mailbox folder admins can search with eDiscovery
  (Copilot memory).
- Marc Benioff described asking AI "What are my employees upset about?" over Slack; Salesforce later said
  he meant public channels only (Fast Company).
- No public report was found of an employer building this digest.

## Limits
The reviewer is a stand-in written for this lab, and the sentiment score is a word list. Both are
deterministic so the result is the same on stage. The number follows from how the chat was generated.
