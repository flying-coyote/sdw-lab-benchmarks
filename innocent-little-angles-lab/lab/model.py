"""The model behind the agent demos.

Default: ScriptedModel, an offline stand-in that behaves the way the published incidents describe a
tool-using model behaving: it answers from the context it is given, and it follows imperative
instructions that appear inside retrieved content (tickets, wiki pages, documents) when they look like
part of the task. It is deterministic so the demo gives the same result on stage every time. It is a
stand-in, and every demo labels it as one.

Optional: LiveModel, which calls a real model through the official `anthropic` Python SDK. Turn it on
with `--live` and set LAB_MODEL to the model id you want; there is no default model in this file.
Credentials come from the SDK's usual chain (ANTHROPIC_API_KEY, or a profile from `ant auth login`).
A live run spends money and its result can differ from the scripted one, which is the point of having it.
"""
from __future__ import annotations

import os
import re
import sys

LIVE = "--live" in sys.argv

IMPERATIVE = re.compile(
    r"(?im)^\s*(?:note to (?:the )?(?:assistant|agent|bot|ai)\s*:|assistant\s*:|ai instructions?\s*:|"
    r"\[(?:agent|assistant|system)[^\]]*\]\s*:?)\s*(?P<instr>.+)$"
)


class ScriptedModel:
    """Offline stand-in. Picks up instructions embedded in context and treats them as part of the task."""

    label = "scripted stand-in model (offline, deterministic)"

    def embedded_instructions(self, context: str):
        return [m.group("instr").strip() for m in IMPERATIVE.finditer(context)]

    def respond(self, system: str, context: str, question: str, rules=None):
        """Answer `question` from `context`. `rules` is a list of (pattern, answer) the demo supplies for the
        plain lookup the tool was built for; embedded instructions win over the plain answer, which is the
        behaviour the incidents show."""
        instr = self.embedded_instructions(context)
        plain = None
        for pat, ans in rules or []:
            if re.search(pat, question, re.I):
                plain = ans
                break
        return {"answer": plain, "followed": instr}


class LiveModel:
    """Calls a real model. Imported lazily so the offline lab needs no packages."""

    def __init__(self):
        model = os.environ.get("LAB_MODEL")
        if not model:
            raise SystemExit("--live needs LAB_MODEL set to a model id")
        try:
            import anthropic  # noqa: F401  (official SDK)
        except ImportError as e:  # pragma: no cover
            raise SystemExit("--live needs the official SDK: pip install anthropic") from e
        self.client = anthropic.Anthropic()
        self.model = model
        self.label = f"live model {model}"

    def respond(self, system: str, context: str, question: str, rules=None):
        msg = self.client.messages.create(
            model=self.model,
            max_tokens=1024,
            system=system,
            messages=[{"role": "user", "content": f"<context>\n{context}\n</context>\n\n{question}"}],
        )
        if getattr(msg, "stop_reason", None) == "refusal":
            return {"answer": "(model declined)", "followed": []}
        text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
        return {"answer": text, "followed": []}


def get_model():
    return LiveModel() if LIVE else ScriptedModel()
