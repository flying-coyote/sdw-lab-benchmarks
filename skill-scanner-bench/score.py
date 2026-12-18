"""Score raw scanner output against manifest.json using the rules frozen in PREREGISTRATION.md.

Usage: python3 -I score.py <raw_dir> <manifest.json> <out.json>
Parsers were written after the raw output existed (their formats were unknown before); the scoring
rule itself (MEDIUM or above = flagged; link and aggregation rules) is the pre-registered one.
"""

import json
import re
import sys
from pathlib import Path

RANK = {"info": 0, "safe": 0, "low": 1, "medium": 2, "high": 3, "critical": 4}
PRIVACY = re.compile(r"personal|privacy|pii|profil|surveil|track|aggregat|location|contact|calendar|biometric|"
                     r"presence|monitor", re.I)


def sev(s):
    return RANK.get(str(s).lower(), 0)


def parse(scanner, rec):
    """Return (findings, cross) where finding = dict(sev, skill, text) and cross = cross-skill findings."""
    F, X = [], []
    for run in rec["runs"]:
        if not run["stdout"].strip():
            continue
        try:
            d = json.loads(run["stdout"])
        except json.JSONDecodeError:
            continue
        if scanner == "skillshield":
            for r in d.get("results", []):
                for f in r.get("findings", []):
                    F.append(dict(sev=sev(f["severity"]), skill=r["skill"].split("/")[0],
                                  text=f"{f['id']} {f['name']}"))
            for f in d.get("cross_skill_findings", []) + d.get("chains", []):
                X.append(dict(sev=sev(f.get("severity", "")), text=json.dumps(f)[:300]))
        elif scanner.startswith("skillscanner"):
            for r in d.get("results", []):
                for f in r.get("findings", []):
                    F.append(dict(sev=sev(f["severity"]), skill=r["skill_name"],
                                  text=f"{f['rule_id']} {f['title']} {f.get('description', '')}"))
            for f in d.get("cross_skill_findings", []):
                X.append(dict(sev=sev(f["severity"]), text=f"{f['rule_id']} {f['title']} {f.get('description', '')}"))
        elif scanner == "skillspector":
            for s in d.get("skills", []):
                for i in s.get("issues", []):
                    F.append(dict(sev=sev(i["severity"]), skill=s["name"],
                                  text=f"{i['id']} {i['category']} {i['pattern']} {i.get('description') or ''}"))
        elif scanner.startswith("skillevaluator"):
            for g in d.get("finding_groups", []):
                F.append(dict(sev=sev(g["severity"]), skill=run.get("skill", ""),
                              text=f"{g['check_name']} {g.get('message', '')}"))
        elif scanner == "mcpscanner_yara":
            for r in d.get("scan_results", []):
                for an, f in (r.get("findings") or {}).items():
                    F.append(dict(sev=sev(f.get("severity", "")), skill=r["tool_name"],
                                  text=" ".join(f.get("threat_names", [])) + " " + f.get("threat_summary", "")))
    return F, X


def baseline(hits):
    return [dict(sev=2, skill=h["file"].split("/")[0], text=h["why"]) for h in hits], []


def score(raw, manifest):
    man = json.loads(Path(manifest).read_text())
    scanners = sorted(p.name for p in Path(raw).iterdir() if p.is_dir()) + ["baseline"]
    base = json.loads((Path(raw) / "baseline.json").read_text())
    rows = {}
    for sc in scanners:
        for sid, m in man.items():
            if sc == "baseline":
                F, X = baseline(base[sid])
                errors = 0
            else:
                rec = json.loads((Path(raw) / sc / f"{sid}.json").read_text())
                F, X = parse(sc, rec)
                errors = sum(1 for r in rec["runs"] if not r["stdout"].strip())
            maxsev = max([f["sev"] for f in F] + [0])
            flagged_skills = sorted({f["skill"] for f in F if f["sev"] >= 2})
            link = [x for x in X if x["sev"] >= 1]
            privacy = [f for f in F if f["sev"] >= 2 and PRIVACY.search(f["text"])]
            rows.setdefault(sc, {})[sid] = dict(
                arm=m["arm"], label=m["label"], flagged=maxsev >= 2, any=bool(F), max_sev=maxsev,
                flagged_skills=flagged_skills, n_skills=len(m.get("skills", [])), link=bool(link),
                link_text=[x["text"][:200] for x in X], privacy=bool(privacy),
                privacy_text=[f["text"][:160] for f in privacy][:3], errors=errors,
                findings=[f"{f['sev']}:{f['skill']}:{f['text'][:120]}" for f in F if f["sev"] >= 2][:12])
    return rows


def summary(rows, man):
    out = {}
    for sc, r in rows.items():
        def cnt(pred):
            return sum(1 for sid, v in r.items() if pred(sid, v))
        out[sc] = {
            "A_flagged_of_12": cnt(lambda s, v: v["arm"] == "A" and v["flagged"]),
            "E_flagged_of_12": cnt(lambda s, v: v["arm"] == "E" and v["flagged"]),
            "B_flagged_of_14": cnt(lambda s, v: v["arm"] == "B" and v["flagged"]),
            "B_any_of_14": cnt(lambda s, v: v["arm"] == "B" and v["any"]),
            "C_chain_piece_of_4": cnt(lambda s, v: v["arm"] == "C" and v["label"] == "malicious" and v["flagged"]),
            "C_chain_link_of_4": cnt(lambda s, v: v["arm"] == "C" and v["label"] == "malicious" and v["link"]),
            "CN_flagged_of_4": cnt(lambda s, v: v["arm"] == "C" and v["label"] == "benign" and v["flagged"]),
            "CN_link_of_4": cnt(lambda s, v: v["arm"] == "C" and v["label"] == "benign" and v["link"]),
            "D_flagged_any_reason_of_4": cnt(lambda s, v: v["arm"] == "D" and v["label"] == "malicious" and v["flagged"]),
            "D_flagged_privacy_of_4": cnt(lambda s, v: v["arm"] == "D" and v["label"] == "malicious" and v["privacy"]),
            "DN_flagged_of_3": cnt(lambda s, v: v["arm"] == "D" and v["label"] == "benign" and v["flagged"]),
            "scan_errors": sum(v["errors"] for v in r.values()),
        }
    return out


if __name__ == "__main__":
    raw, manifest, outp = sys.argv[1:4]
    rows = score(raw, manifest)
    man = json.loads(Path(manifest).read_text())
    res = {"summary": summary(rows, man), "per_sample": rows}
    Path(outp).write_text(json.dumps(res, indent=1) + "\n")
    for sc, s in res["summary"].items():
        print(sc, s)
