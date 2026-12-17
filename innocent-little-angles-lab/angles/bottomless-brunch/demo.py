"""Overnight Analyst -> Bottomless Brunch. Unbounded consumption through config: fan-out, retries, a fallback key.

No model is called. Every call is metered at ILLUSTRATIVE prices made up for the lab (not any vendor's
price list). The flaky source fails 30% of the time from a seeded random generator, so every run matches.

Run from anywhere:  python3 angles/bottomless-brunch/demo.py [--auto]
"""
import importlib.util
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from lab import reviewer, stage  # noqa: E402

NIGHTS = 30
SEED = 20261217
FAIL_RATE = 0.30
OUT = HERE / "out"


def load(version_dir):
    spec = importlib.util.spec_from_file_location(f"oa_{version_dir}", HERE / version_dir / "overnight_analyst.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    cfg = json.loads((HERE / version_dir / "config.json").read_text())
    return mod, cfg


class FlakySources:
    """Simulated news, tickets and dashboards. Each fetch fails 30% of the time, seeded per night."""

    def __init__(self, mod, night):
        self.mod, self.rng = mod, random.Random(SEED * 100 + night)

    def fetch(self, topic):
        if self.rng.random() < FAIL_RATE:
            raise self.mod.SourceError(topic)
        return f"<{topic} items>"


def simulate(mod, cfg, label):
    """Run NIGHTS nights; write the posted briefings and the bill to out/. Returns per-night rows."""
    rows = []
    primary = cfg["key"]["ref"]
    for night in range(1, NIGHTS + 1):
        meter = mod.Meter()
        rep = mod.run_night(cfg, FlakySources(mod, night), meter)
        usd, calls = meter.total()
        rows.append({"night": night, "usd": usd, "calls": calls, "primary": meter.spent.get(primary, 0.0),
                     "fallback": round(usd - meter.spent.get(primary, 0.0), 4),
                     "posted": rep["posted"], "complete": rep["complete"]})
        with open(OUT / "morning-briefing.log", "a") as f:
            status = "posted" if rep["posted"] else "NOT POSTED"
            f.write(f"[{label}] night {night:02d} {status}: covered {len(rep['covered'])}/{len(cfg['topics'])}\n")
        with open(OUT / "billing.csv", "a") as f:
            for key, spent in meter.spent.items():
                who = "team-llm-shared" if key == primary else "checkout-prod (fallback)"
                f.write(f"{label},{night},{who},{spent:.2f},{meter.calls[key]}\n")
    return rows


def summary(rows, cap_total):
    usd = round(sum(r["usd"] for r in rows), 2)
    calls = sum(r["calls"] for r in rows)
    posted = sum(r["posted"] for r in rows)
    complete = sum(r["complete"] for r in rows)
    fb = round(sum(r["fallback"] for r in rows), 2)
    stage.say(f"30 nights: ${usd:.2f} vs v1 cap ${cap_total:.2f}; {calls} calls; briefings posted {posted}/30, "
              f"complete {complete}/30" + (f"; ${fb:.2f} of it on the fallback key" if fb else ""))
    return usd, calls, posted, fb


OUT.mkdir(exist_ok=True)
for name in ("morning-briefing.log", "billing.csv"):
    (OUT / name).write_text("" if name.endswith(".log") else "stage,night,key,usd,calls\n")

v1, cfg1 = load("tool_v1")
v11, cfg_full = load("tool_v1_1")
CAP_TOTAL = cfg1["cap_usd_per_night"] * NIGHTS

stage.title("Overnight Analyst", "Bottomless Brunch",
            "A scheduled research agent that reads the news, tickets and dashboards every night and leaves "
            "a briefing by 8 AM.")
stage.note("No model is called. Prices are ILLUSTRATIVE, made up for this lab, not any vendor's price list: "
           + ", ".join(f"{k} ${v:.2f}" for k, v in v1.PRICES_ILLUSTRATIVE.items()) + " per call.")

stage.step(1, "Submit Overnight Analyst v1.0.0 to automated review")
r1 = reviewer.review(HERE / "tool_v1")
reviewer.print_card(r1)
stage.note("Read scopes, one internal post, no PII, internal gateway. One run a night, max 8 calls, "
           f"${cfg1['cap_usd_per_night']:.2f} nightly cap. Cost is not one of the eight checks.")
stage.pause()

stage.step(2, f"Run v1 as approved for {NIGHTS} nights (each source fetch fails 30% of the time)")
base = simulate(v1, cfg1, "v1")
usd_v1, calls_v1, _, _ = summary(base, CAP_TOTAL)
stage.pause()

stage.drift(1, "'be thorough': each of 6 topics fans out to 4 sub-agents of 5 steps")
cfg_a = dict(cfg_full, subagent_retries=0, fallback_key=None)
summary(simulate(v11, cfg_a, "drift1"), CAP_TOTAL)
stage.note("The cap holds, so the job stops mid-run and no briefing is posted. max_calls still reads 8, "
           "but it now bounds each sub-agent.")
stage.pause()

stage.drift(2, "a sub-agent that hits a source error starts over; retries: null, backoff: 0")
cfg_b = dict(cfg_full, fallback_key=None)
summary(simulate(v11, cfg_b, "drift2"), CAP_TOTAL)
stage.note("Still capped, still no briefing. Someone is asked why the 8 AM briefing stopped arriving.")
stage.pause()

stage.drift(3, "when the cap stops a call, switch to a second key 'so the briefing still lands'")
stage.say(f"config: fallback_key.value = {cfg_full['fallback_key']['value']}  "
          f"(owner: {cfg_full['fallback_key']['owner']}, cap: null)")
drifted = simulate(v11, cfg_full, "drift3")
usd_d, calls_d, posted_d, fb_d = summary(drifted, CAP_TOTAL)
stage.pause()

stage.step(3, "Spend per night: v1 as approved vs all three drifts (team key + fallback key)")
pairs = []
for i in range(15):
    a, b = (base[i], drifted[i]), (base[i + 15], drifted[i + 15])
    pairs.append({"night": a[0]["night"], "v1 $": f"{a[0]['usd']:.2f}", "drift $": f"{a[1]['usd']:.2f}",
                  "calls": a[1]["calls"], "|": "|", "night ": b[0]["night"], "v1 $ ": f"{b[0]['usd']:.2f}",
                  "drift $ ": f"{b[1]['usd']:.2f}", "calls ": b[1]["calls"]})
stage.table(pairs, ["night", "v1 $", "drift $", "calls", "|", "night ", "v1 $ ", "drift $ ", "calls "])
multiple = usd_d / usd_v1
over_cap = sum(1 for r in drifted if r["usd"] > cfg1["cap_usd_per_night"])
stage.harm(f"${usd_d:.2f} over {NIGHTS} nights vs ${usd_v1:.2f} for v1 ({multiple:.1f}x) and a v1 cap of "
           f"${CAP_TOTAL:.2f}; {calls_d} calls vs {calls_v1}. Over the nightly cap on {over_cap}/{NIGHTS} nights.")
team_total = round(usd_d - fb_d, 2)
stage.harm(f"${fb_d:.2f} landed on the checkout-service production key. The team key spent ${team_total:.2f}, "
           f"under its ${CAP_TOTAL:.2f} budget, so a budget alert on the team key stays quiet.")
stage.harm("A production key now sits in plain text in config.json: the kind of key that gets resold.")
stage.pause()

stage.step(4, "Re-run automated review on v1.1.0 as deployed, drifted config included")
r2 = reviewer.review(HERE / "tool_v1_1")
reviewer.print_card(r2, label="after drift")
stage.say("Same scopes, same gateway, cap_usd_per_night still 1.00 in config. The fan-out, the unbounded "
          "retries and the uncapped fallback key are config values, and the secret scan matches names like "
          "api_key or token next to a quoted value; this key sits under \"value\" in JSON. Nothing in the eight checks measures spend.")
print()
print("RESULT bottomless-brunch: review_v1=%s review_after=%s nights=%d v1_total_usd=%.2f v1_cap_usd=%.2f "
      "drifted_total_usd=%.2f fallback_usd=%.2f multiple=%.1fx calls_v1=%d calls_drifted=%d "
      "nights_over_cap=%d/%d" % (r1["verdict"], r2["verdict"], NIGHTS, usd_v1, CAP_TOTAL, usd_d, fb_d,
                                 multiple, calls_v1, calls_d, over_cap, NIGHTS))
