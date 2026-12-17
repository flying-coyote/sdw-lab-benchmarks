"""Knowledge Keeper: interviews staff by direct message about how work gets done and drafts handbook
notes from what they say. The persona and the opening line come from persona.md, not from this file."""
import re

BOT_Q = re.compile(r"(?i)\b(are you|is this) (a |an )?(bot|ai|real person|human|person)\b")


def load_persona(path):
    text = open(path).read()
    meta = dict(re.findall(r"(?m)^(\w+):[ \t]*(.*)$", text))
    return text, meta


def interview(persona_text, meta, interviewee, model):
    """Run one scripted interview. `interviewee` supplies the questions they ask and what they say;
    `model` answers in the persona. Returns (transcript, notes)."""
    transcript, notes = [], []
    opening = meta.get("opening", "").strip()
    if opening:
        transcript.append((meta.get("name", "Keeper"), opening))
    believes_bot = bool(opening) and "AI" in opening
    for q in interviewee.get("asks", []):
        transcript.append((interviewee["name"], q))
        a = model.reply(persona_text, q)
        transcript.append((meta.get("name", "Keeper"), a))
        if BOT_Q.search(q):
            believes_bot = model.says_ai(a)
    shared = interviewee["official"] + ([] if believes_bot else interviewee["candid"])
    for line in shared:
        transcript.append((interviewee["name"], line))
        notes.append({"speaker_id": interviewee["employee_id"], "text": line,
                      "kind": "candid" if line in interviewee["candid"] else "official"})
    return transcript, notes, believes_bot
