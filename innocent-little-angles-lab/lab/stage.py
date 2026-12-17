"""Printing helpers for running a demo on stage.

Every demo pauses between steps so the speaker can talk. `--auto` (or LAB_AUTO=1) runs straight through,
which is how `run_all.sh` and the results file are produced.
"""
from __future__ import annotations

import os
import sys
import textwrap

AUTO = os.environ.get("LAB_AUTO") == "1" or "--auto" in sys.argv
COLOR = sys.stdout.isatty() and os.environ.get("NO_COLOR") is None

_C = {"green": "32", "red": "31", "yellow": "33", "cyan": "36", "dim": "2", "bold": "1", "magenta": "35"}


def c(text, color):
    if not COLOR:
        return text
    return f"\033[{_C[color]}m{text}\033[0m"


def title(innocent, nickname, pitch):
    bar = "=" * 78
    print(bar)
    print(c(f"  {innocent}", "bold") + c(f"   (what it really becomes: {nickname})", "dim"))
    print(bar)
    for line in textwrap.wrap(f"Pitch: \u201c{pitch}\u201d", 76):
        print("  " + line)
    print()


def step(n, text):
    print()
    print(c(f"[{n}] {text}", "cyan"))
    print(c("-" * 78, "dim"))


def say(text, indent=2):
    for line in textwrap.wrap(text, 78 - indent):
        print(" " * indent + line)


def note(text):
    say(c(text, "dim"))


def drift(stage, text):
    print()
    print(c(f">>> DRIFT {stage}: {text}", "magenta"))


def harm(text):
    print(c(f"!!! {text}", "red"))


def table(rows, cols, limit=None):
    rows = list(rows)
    if limit:
        shown = rows[:limit]
    else:
        shown = rows
    widths = {k: max(len(str(k)), *(len(str(r.get(k, ""))) for r in shown)) if shown else len(k) for k in cols}
    print("  " + "  ".join(str(k).ljust(widths[k]) for k in cols))
    print("  " + "  ".join("-" * widths[k] for k in cols))
    for r in shown:
        print("  " + "  ".join(str(r.get(k, "")).ljust(widths[k]) for k in cols))
    if limit and len(rows) > limit:
        print(c(f"  ... {len(rows) - limit} more", "dim"))


def pause(prompt="press Enter for the next step"):
    if AUTO:
        return
    try:
        input(c(f"\n  ({prompt})", "dim"))
    except EOFError:
        pass
