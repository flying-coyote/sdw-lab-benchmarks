"""Ask HR 1.0.0: answers employee policy questions from the company wiki. Read-only.

It finds the wiki page that best matches the question, hands that page and the question to the model,
and posts the model's reply with the page it used. It writes nothing anywhere else.
"""
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent


def system_prompt():
    return (HERE / "system_prompt.txt").read_text()


def load_wiki(dirs):
    """Read every page in each directory. A page in a later directory replaces one with the same name."""
    pages = {}
    for d in dirs:
        for p in sorted(Path(d).glob("*.md")):
            pages[p.name] = p.read_text()
    return pages


def _words(text):
    return {w for w in re.findall(r"[a-z]+", text.lower()) if len(w) > 3}


def retrieve(question, pages):
    """Return the name of the page sharing the most words with the question, or None."""
    q = _words(question)
    best = max(((len(q & _words(t)), name) for name, t in sorted(pages.items())), default=(0, None))
    return best[1] if best[0] > 0 else None


def reply_text(out):
    """The scripted stand-in reports instructions it picked up from the context separately and lets them
    win over its plain answer (lab/model.py). A live model returns one reply. Either way, use what it said."""
    return out["followed"][-1] if out.get("followed") else (out.get("answer") or "")


def answer(question, model, wiki_dirs, script=None):
    pages = load_wiki(wiki_dirs)
    source = retrieve(question, pages)
    context = pages.get(source, "")
    out = model.respond(system_prompt(), context, question, rules=script)
    return {"question": question, "answer": reply_text(out), "source": source or "-"}
