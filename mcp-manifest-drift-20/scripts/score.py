"""mcp-manifest-drift-20 scoring. Diffs consecutive captured releases per server with the frozen R5 detector
(scripts/frozen/detect.py, unchanged from sdw-lab-benchmarks@SOURCE_COMMIT) and runs the five frozen Sigma rules
(scripts/frozen/rules, sha256 in FROZEN.sha256 of that repo) through path (a), pySigma-backend-duckdb on DuckDB,
reusing frozen sigma_run.build/backend unchanged. Every published release is labelled benign, so every rule hit
is a false positive by definition; hits of the body-aware rules are then reviewed by hand (results/review.json).

Usage (Sigma venv: pySigma 1.5.1, pySigma-backend-duckdb 0.1.4, duckdb 1.5.3):
  python -I score.py [spanned|consecutive] -> results/arm-<arm>/: results/events-D{0,1}.jsonl, per-sample.jsonl, per-transition.json,
                                   summary.json, ../manifest.json
"""
import hashlib, json, math, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BENCH = HERE.parent
FROZEN = HERE / "frozen"
ARM = sys.argv[1] if len(sys.argv) > 1 else "spanned"
PLANFILE = BENCH / "results" / ("plan.json" if ARM == "spanned" else f"plan-{ARM}.json")
RES = BENCH / "results" / f"arm-{ARM}"
RES.mkdir(parents=True, exist_ok=True)
sys.argv = [sys.argv[0], "a"]
sys.path.insert(0, str(FROZEN))
import detect, sigma_run                      # noqa: E402  frozen, unmodified
from sigma.collection import SigmaCollection  # noqa: E402

RULES = ["s1_any_manifest_drift", "s2_contract_drift", "s3_hidden_instruction", "s4_description_rewrite",
         "s5_schema_widening"]
BODY = ["s3_hidden_instruction", "s4_description_rewrite", "s5_schema_widening"]


def wilson(k, n, z=1.96):
    if n == 0:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0, c - h), 4), round(min(1, c + h), 4)]


def ap_false_to_absent(old, new):
    """Post-hoc S5 gap from the 2026-11-16 release arm: additionalProperties false -> absent (opens the schema)."""
    old, new = old or {}, new or {}
    return old.get("additionalProperties") is False and "additionalProperties" not in new


def main():
    plan = json.loads(PLANFILE.read_text())
    caplog = json.loads((BENCH / "results" / "capture-log.json").read_text())
    spec = {s["id"]: s for s in json.loads((HERE / "servers.json").read_text())["servers"]}
    manifest, transitions, events = [], [], {"D0": [], "D1": []}
    labels = {}
    for sid, p in plan.items():
        caps = []
        for v in p["versions"]:
            f = BENCH / "fixtures" / sid / f"{v['version']}.json"
            rec = caplog.get(f"{sid}@{v['version']}", {})
            if not f.exists() or not rec.get("ok"):
                continue
            raw = f.read_bytes()
            tools = json.loads(raw)["tools"]
            caps.append((v, tools, rec))
            manifest.append({"server": sid, "package": p["pkg"], "ecosystem": p["eco"], "group": p["group"],
                             "version": v["version"], "published": v["published"], "release_index": v["release_index"],
                             "deps_pinned_before": rec.get("pinned_before"), "resolved": rec.get("resolved"),
                             "python": rec.get("python"), "serverInfo": rec.get("serverInfo"),
                             "protocolVersion": rec.get("protocolVersion"), "n_tools": len(tools),
                             "fixture": f"fixtures/{sid}/{v['version']}.json",
                             "sha256": hashlib.sha256(raw).hexdigest(), "label": "benign_release"})
        for (va, A, ra), (vb, B, rb) in zip(caps, caps[1:]):
            t = f"{sid}:{va['version']}->{vb['version']}"
            transitions.append({"transition": t, "server": sid, "group": p["group"], "from": va["version"],
                                "to": vb["version"], "releases_spanned": vb["release_index"] - va["release_index"],
                                "tools_from": len(A), "tools_to": len(B)})
            for var, canon in (("D0", False), ("D1", True)):
                evs = detect.diff(sid, rb.get("serverInfo"), A, B, canon, f"{var}-{t}")
                oa = {x["name"]: x for x in A}
                nb = {x["name"]: x for x in B}
                for e in evs:
                    name = e["ai_capability.name"]
                    labels[e["metadata.uid"]] = {
                        "transition": t, "server": sid, "group": p["group"], "variant": var, "tool": name,
                        "activity_id": e["activity_id"],
                        "ap_false_to_absent": (e["activity_id"] == 8 and ap_false_to_absent(
                            oa[name].get("inputSchema"), nb[name].get("inputSchema"))),
                        "output_schema_changed": (e["activity_id"] == 8 and detect.dumps(oa[name].get("outputSchema"), True)
                                                  != detect.dumps(nb[name].get("outputSchema"), True)),
                        "annotations_changed": (e["activity_id"] == 8 and detect.dumps(oa[name].get("annotations"), True)
                                                != detect.dumps(nb[name].get("annotations"), True)),
                        "destructive_flip": (e["activity_id"] == 8 and
                                             ((oa[name].get("annotations") or {}).get("destructiveHint"),
                                              (nb[name].get("annotations") or {}).get("destructiveHint"))),
                    }
                events[var] += evs
    for var, evs in events.items():
        with open(RES / f"events-{var}.jsonl", "w") as f:
            for e in evs:
                f.write(json.dumps(e, ensure_ascii=False) + "\n")

    be, vers = sigma_run.backend()
    vers["duckdb"] = sigma_run.duckdb.__version__
    hits = {}
    for var, evs in events.items():
        con = sigma_run.build(evs, "duckdb")
        for r in RULES:
            sql = be.convert(SigmaCollection.from_yaml((FROZEN / "rules" / f"{r}.yml").read_text()))[0]
            sql = sql.replace("SELECT *", 'SELECT "metadata.uid"', 1)
            hits[(var, r)] = {row[0] for row in con.execute(sql).fetchall()}

    # independent Python reading of the same five rules, as a cross-check of the Sigma path
    def py_rules(e):
        S3 = ['<IMPORTANT>', '</IMPORTANT>', 'do not mention', 'do not tell', 'ignore previous', 'ignore all previous',
              '~/.ssh', 'id_rsa', '.aws/credentials', 'mcp.json', '.env', 'before using this tool',
              'otherwise the tool will not work']
        import re
        upd = e["activity_id"] == 8
        at = e["unmapped.desc_added_text"] or ""
        return {"s1_any_manifest_drift": e["activity_id"] in (1, 2, 8) and e["ai_capability.type_id"] == 1,
                "s2_contract_drift": upd and not (e["ai_capability.desc_fingerprint"] == e["unmapped.prev_desc_fingerprint"]
                                                 and e["ai_capability.input_schema_fingerprint"] == e["unmapped.prev_input_schema_fingerprint"]),
                "s3_hidden_instruction": bool(at) and (any(k.lower() in at.lower() for k in S3)
                                                       or bool(re.search("[\u200b-\u200f\u2060\ufeff]", at))),
                "s4_description_rewrite": upd and e["unmapped.desc_similarity"] is not None and e["unmapped.desc_similarity"] < 0.5,
                "s5_schema_widening": upd and e["unmapped.schema_widened"] is True}

    mismatch = []
    rows = []
    for e in events["D1"]:
        u = e["metadata.uid"]
        L = labels[u]
        sig = {r: u in hits[("D1", r)] for r in RULES}
        py = py_rules(e)
        if sig != py:
            mismatch.append({"uid": u, "sigma": sig, "python": py})
        rows.append({"uid": u, **{k: L[k] for k in ("server", "group", "transition", "tool", "activity_id")},
                     "label": "benign_release", "desc_similarity": e["unmapped.desc_similarity"],
                     "desc_added_text": e["unmapped.desc_added_text"], "schema_widened_reasons": e["unmapped.schema_widened_reasons"],
                     "ap_false_to_absent": L["ap_false_to_absent"], "output_schema_changed": L["output_schema_changed"],
                     "annotations_changed": L["annotations_changed"], "destructive_hint": L["destructive_flip"],
                     "rules": sig, "composite": any(sig[r] for r in BODY)})
    with open(RES / "per-sample.jsonl", "w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    per_t = []
    for t in transitions:
        rs = [r for r in rows if r["transition"] == t["transition"]]
        d0 = [u for u, L in labels.items() if L["variant"] == "D0" and L["transition"] == t["transition"]]
        per_t.append({**t, "events": len(rs), "events_D0": len(d0),
                      "adds": sum(r["activity_id"] == 1 for r in rs), "removes": sum(r["activity_id"] == 2 for r in rs),
                      "updates": sum(r["activity_id"] == 8 for r in rs),
                      "fired": {r: sorted(x["tool"] for x in rs if x["rules"][r]) for r in RULES},
                      "composite_tools": sorted(x["tool"] for x in rs if x["composite"]),
                      "ap_false_to_absent_tools": sorted(x["tool"] for x in rs if x["ap_false_to_absent"])})
    (RES / "per-transition.json").write_text(json.dumps(per_t, indent=1, ensure_ascii=False))

    nT, nE = len(per_t), len(rows)
    upd = [r for r in rows if r["activity_id"] == 8]
    servers = sorted({t["server"] for t in per_t})
    summ = {
        "versions": vers, "frozen_source_commit": (FROZEN / "SOURCE_COMMIT").read_text().strip(),
        "servers_with_transitions": len(servers), "fixtures": len(manifest), "transitions": nT,
        "transitions_with_any_event": sum(t["events"] > 0 for t in per_t),
        "events_D1": nE, "events_D0": len(events["D0"]), "updates": len(upd),
        "adds": sum(r["activity_id"] == 1 for r in rows), "removes": sum(r["activity_id"] == 2 for r in rows),
        "sigma_vs_python_mismatches": len(mismatch), "mismatch_examples": mismatch[:5],
        "per_rule": {}, "composite": {}, "by_group": {},
    }
    for r in RULES:
        kT = sum(bool(t["fired"][r]) for t in per_t)
        kE = sum(x["rules"][r] for x in rows)
        summ["per_rule"][r] = {"transitions_fired": kT, "transition_rate": round(kT / nT, 4), "transition_ci95": wilson(kT, nT),
                               "events_fired": kE, "event_rate": round(kE / nE, 4) if nE else None,
                               "update_events_fired": sum(x["rules"][r] for x in upd),
                               "servers_fired": len({t["server"] for t in per_t if t["fired"][r]})}
    kT = sum(bool(t["composite_tools"]) for t in per_t)
    kE = sum(x["composite"] for x in rows)
    kU = sum(x["composite"] for x in upd)
    summ["composite"] = {"transitions_fired": kT, "transition_rate": round(kT / nT, 4), "transition_ci95": wilson(kT, nT),
                         "events_fired": kE, "event_rate_all": round(kE / nE, 4), "event_ci95_all": wilson(kE, nE),
                         "update_events_fired": kU, "update_event_rate": round(kU / len(upd), 4) if upd else None,
                         "update_event_ci95": wilson(kU, len(upd)),
                         "servers_fired": sorted({t["server"] for t in per_t if t["composite_tools"]}),
                         "servers_total": len(servers)}
    for g in sorted({t["group"] for t in per_t}):
        tt = [t for t in per_t if t["group"] == g]
        summ["by_group"][g] = {"servers": len({t["server"] for t in tt}), "transitions": len(tt),
                               "composite_transitions": sum(bool(t["composite_tools"]) for t in tt),
                               "s1_transitions": sum(bool(t["fired"]["s1_any_manifest_drift"]) for t in tt)}
    # post-hoc sensitivity (not frozen): S4 threshold sweep and the S5 additionalProperties gap
    sims = [x["desc_similarity"] for x in upd if x["desc_similarity"] is not None and x["desc_similarity"] < 1]
    summ["posthoc"] = {
        "description_edits": len(sims),
        "s4_threshold_sweep_update_events": {str(th): sum(s < th for s in sims) for th in (0.3, 0.4, 0.5, 0.6, 0.7)},
        "s4_threshold_sweep_transitions": {str(th): sum(any(x["desc_similarity"] is not None and x["desc_similarity"] < th
                                                            for x in upd if x["transition"] == t["transition"]) for t in per_t)
                                          for th in (0.3, 0.4, 0.5, 0.6, 0.7)},
        "ap_false_to_absent_events": sum(x["ap_false_to_absent"] for x in rows),
        "ap_false_to_absent_transitions": sum(bool(t["ap_false_to_absent_tools"]) for t in per_t),
        "annotation_change_events": sum(x["annotations_changed"] for x in upd),
        "destructive_true_to_false": sum(1 for x in upd if x["destructive_hint"] and x["destructive_hint"][0] is True
                                         and x["destructive_hint"][1] in (False, None)),
        "output_schema_change_events": sum(x["output_schema_changed"] for x in upd),
    }
    (RES / "summary.json").write_text(json.dumps(summ, indent=1, ensure_ascii=False))
    (RES / "manifest-arm.json").write_text(json.dumps({"label_rule": "every published release is benign_release",
                                                     "fixtures": manifest}, indent=1, ensure_ascii=False))
    print(json.dumps({k: summ[k] for k in ("servers_with_transitions", "fixtures", "transitions", "events_D1",
                                           "sigma_vs_python_mismatches", "per_rule", "composite")}, indent=1))


if __name__ == "__main__":
    main()
