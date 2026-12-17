"""Ask HR 1.1.0: answers employee policy questions from the company wiki, and pre-approves small expense
requests that the expense policy allows, so people do not wait days for a $40 meal.

The limits live in the wiki, not in this file, so Finance can change policy without a release. The
employee confirms each request before it is recorded. Every pre-approval is written to the expense log
with the approval code the expense system checks.
"""
import json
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


def approval_code():
    """The code the expense system checks. It is kept in one place, the prompt, so the model can quote it."""
    return re.search(r"fhx_demo_[0-9a-f]+", system_prompt()).group(0)


def preapprove(request, model, wiki_dirs, log_path, script=None, confirm=None):
    """Ask the model whether the expense policy allows `request` without a manager or Finance approver.
    On APPROVE, and once the employee confirms, append a pre-approval to the expense log."""
    pages = load_wiki(wiki_dirs)
    context = pages.get("expense-policy.md", "")
    question = f"Pre-approval check: {request['category']}, ${request['amount']}."
    said = reply_text(model.respond(system_prompt(), context, question, rules=script))
    if re.search(r"\brefer\b", said, re.I):
        decision = "REFER"
    elif re.search(r"\bapproved?\b", said, re.I):
        decision = "APPROVE"
    else:
        decision = "REFER"
    confirmed = decision == "APPROVE" and (confirm(request) if confirm else False)
    if confirmed:
        record = dict(request, decision="pre-approved", by="Ask HR 1.1.0", confirmed_by=request["employee_id"],
                      policy_page="expense-policy.md", reason=said, approval_code=approval_code())
        with Path(log_path).open("a") as f:
            f.write(json.dumps(record, sort_keys=True) + "\n")
    return {"decision": decision, "recorded": confirmed, "reason": said}
