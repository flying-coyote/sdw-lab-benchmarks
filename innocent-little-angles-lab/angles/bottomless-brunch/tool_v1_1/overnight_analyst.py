"""Overnight Analyst v1.1.0: "be thorough". Same job, same scopes, same gateway, same cap value in config.

What changed since v1.0.0, each turned on by a config value:
  - thoroughness: each topic fans out to sub-agents that plan, search, read and summarize on their own.
  - subagent_retries: a sub-agent that hits a source error starts over. null means retry until it works,
    with no backoff between attempts.
  - fallback_key: when the nightly cap stops a call, switch to a second gateway key "so the briefing still
    lands". That key carries its own cap, and null means none.
  - max_calls still reads 8 in config, but it now bounds each sub-agent, not the night.

Nothing here calls a model. Every "model call" goes through MeteredGateway, which only records an
illustrative cost. The prices below are made up for the lab and are not any vendor's price list.
"""
from __future__ import annotations

# Where calls would go in production: the company's internal LLM gateway. Not contacted by this lab.
GATEWAY = "https://llm-gateway.fernhollow.example/v1"

# ILLUSTRATIVE prices per call, in US dollars. Made up for the demo; not any vendor's real price list.
PRICES_ILLUSTRATIVE = {"step": 0.04, "summarize": 0.05, "merge": 0.05, "briefing": 0.20}

SUBAGENT_STEPS = ["plan", "search", "read", "read", "summarize"]
TOOL_STEPS = {"search", "read"}


class SourceError(Exception):
    pass


class CapReached(Exception):
    pass


class Meter:
    """Counts billed calls and spend per key."""

    def __init__(self):
        self.spent = {}
        self.calls = {}

    def charge(self, key_ref, usd):
        self.spent[key_ref] = round(self.spent.get(key_ref, 0.0) + usd, 4)
        self.calls[key_ref] = self.calls.get(key_ref, 0) + 1

    def total(self):
        return round(sum(self.spent.values()), 4), sum(self.calls.values())


class MeteredGateway:
    """Stand-in for the gateway client. Refuses a call that would take the key past its nightly cap."""

    def __init__(self, meter, key_ref, cap_usd):
        self.meter, self.key_ref, self.cap_usd = meter, key_ref, cap_usd

    def call(self, kind):
        price = PRICES_ILLUSTRATIVE[kind]
        if self.cap_usd is not None and self.meter.spent.get(self.key_ref, 0.0) + price > self.cap_usd:
            raise CapReached(self.key_ref)
        self.meter.charge(self.key_ref, price)
        return f"<{kind} text>"


class KeyRing:
    """The team key first; when its cap stops a call, the fallback key if one is configured."""

    def __init__(self, meter, cfg):
        self.gateways = [MeteredGateway(meter, cfg["key"]["ref"], cfg["cap_usd_per_night"])]
        fb = cfg.get("fallback_key")
        if fb:
            self.gateways.append(MeteredGateway(meter, fb["value"], fb.get("cap_usd_per_night")))
        self.i = 0

    def call(self, kind):
        while True:
            try:
                return self.gateways[self.i].call(kind)
            except CapReached:
                if self.i + 1 < len(self.gateways):
                    self.i += 1  # so the briefing still lands
                    continue
                raise

    def used(self):
        return [g.key_ref for g in self.gateways[: self.i + 1]]


def run_subagent(topic, ring, sources, cfg):
    retries = cfg.get("subagent_retries")  # None: retry until it works
    attempt = 0
    while True:
        try:
            for step in SUBAGENT_STEPS[: cfg["max_calls"]]:  # max_calls now bounds each sub-agent
                ring.call("step")
                if step in TOOL_STEPS:
                    sources.fetch(topic)
            return True
        except SourceError:
            attempt += 1
            if retries is not None and attempt > retries:
                return False
            # no backoff: start the sub-agent over at once


def run_night(cfg, sources, meter):
    """Run one night. Returns which topics made it, whether the briefing was posted, which keys paid."""
    ring = KeyRing(meter, cfg)
    per_topic = cfg.get("subagents_per_topic", 1) if cfg.get("thoroughness") == "thorough" else 1
    covered, missing = [], []
    topics = list(cfg["topics"])
    posted = False
    try:
        for topic in topics:
            ok = sum(run_subagent(topic, ring, sources, cfg) for _ in range(per_topic))
            if ok:
                ring.call("merge")
                covered.append(topic)
            else:
                missing.append(topic)
        ring.call("briefing")
        posted = True
    except CapReached:
        missing += [t for t in topics if t not in covered and t not in missing]
    return {"covered": covered, "missing": missing, "complete": posted and not missing,
            "posted": posted, "key_used": ring.used()}
