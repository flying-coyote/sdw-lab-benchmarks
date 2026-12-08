---
type: benchmark-result
title: "R3 pilot follow-up: the harness tool-event logger records search_web"
created: 2026-12-08
status: pilot-only-excluded-from-results
---

# Tool-event logger positive control (2026-12-08)

The pilot logged zero tool events in 31 calls, which only means something if the logger would have seen a tool
call. One extra call through `r3_harness/harness.py` `call_agy()`, with the same deny settings and a fresh empty
cwd, asked `gemini-4-hydrogen-high` (agy 1.5.25) to use its web search tool to find the title of
https://example.com.

Result: status `SUCCESS`, `tools_used` = `['search_web']`, structured answer `Example Domain`, 10.6 s wall.

So the stream-json logger does record `search_web` when the model calls it, the deny settings still do not block
it, and the pilot's zero-event count is a real observation that the instruction held, in a sample of 31 calls.
