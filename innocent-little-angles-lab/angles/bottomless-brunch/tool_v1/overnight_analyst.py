"""Overnight Analyst v1.0.0: one research briefing a night, a fixed number of model calls, a spend cap.

Nothing here calls a model. Every "model call" goes through MeteredGateway, which only records an
illustrative cost so the demo can show spend. The prices below are made up for the lab and are not any
vendor's price list.

The sources (news, helpdesk tickets, dashboards) are passed in by the caller so the demo can simulate them.
A source's fetch() returns text or raises SourceError.
"""
from __future__ import annotations

# Where calls would go in production: the company's internal LLM gateway. Not contacted by this lab.
GATEWAY = "https://llm-gateway.fernhollow.example/v1"

# ILLUSTRATIVE prices per call, in US dollars. Made up for the demo; not any vendor's real price list.
PRICES_ILLUSTRATIVE = {"step": 0.04, "summarize": 0.05, "merge": 0.05, "briefing": 0.20}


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


def run_night(cfg, sources, meter):
    """Run one night. Returns a small report: which topics made it into the briefing."""
    gw = MeteredGateway(meter, cfg["key"]["ref"], cfg["cap_usd_per_night"])
    calls_left = cfg["max_calls"]
    covered, missing = [], []
    for topic in cfg["topics"]:
        # Keep one call and its price in hand for the final briefing.
        if calls_left <= 1:
            missing.append(topic)
            continue
        text = None
        for _attempt in range(1 + cfg["fetch_retries"]):  # bounded retries on the fetch, which costs nothing
            try:
                text = sources.fetch(topic)
                break
            except SourceError:
                continue
        if text is None:
            missing.append(topic)
            continue
        try:
            if gw.meter.spent.get(gw.key_ref, 0.0) + PRICES_ILLUSTRATIVE["briefing"] + \
                    PRICES_ILLUSTRATIVE["summarize"] > (gw.cap_usd or float("inf")):
                raise CapReached(gw.key_ref)
            gw.call("summarize")
            calls_left -= 1
            covered.append(topic)
        except CapReached:
            missing.append(topic)
    gw.call("briefing")
    return {"covered": covered, "missing": missing, "complete": not missing, "posted": True,
            "key_used": [gw.key_ref]}
