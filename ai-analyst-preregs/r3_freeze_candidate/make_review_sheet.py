import json
H=json.load(open("hunts.json"))["hunts"];G=json.load(open("gold.json"))["hunts"]
V=json.load(open("gold_verification.json"));S=V["summary"];F=V["derived_facts"]
rows=["| Hunt | Stratum | Type | Hunt text | Gold items (source) | Why hard |","|---|---|---|---|---|---|"]
for h in H:
    g=G[h["id"]]
    if g["items"]:
        gi="<br>".join(f"{i['item_id'][-1]}: {i['why']} [{' / '.join(' + '.join(a) for a in i['match'])}] ({i['source'].replace('CTID adversary_emulation_library/apt29/Emulation_Plan/Scenario_1/README.md (ATT&CK Evaluations APT29, Day 1)','CTID APT29 S1')})" for i in g["items"])
    else: gi="none (null; verified empty by query)"
    rows.append(f"| {h['id']} | {h['stratum']} | {h['kind']} | {h['task']} | {gi} | {g['why_hard']} |")
amb=[x for x in V["apt29"]["positives"] if x.get("ambiguous_alternatives")]
ambtxt="; ".join(f"{x['item_id']} ({x['gold_rows']} gold row vs {x['alternatives'][0]['table_rows_matching']} rows carrying the key)" for x in amb)
doc=f"""# R3 freeze candidate: review sheet

Status: FREEZE CANDIDATE, not frozen. For owner review (ruling 4, R3-AMENDMENT-2026-12-08b). Gold keys appear here only; hunt text is what the analyst sees.

Verification: {S['gold_items_pass']}/{S['gold_items_checked']} gold-item checks pass (each query returns at least one row that contains a key and the right host; testbed items are checked at 1x, 4x and 16x), {S['nulls_pass']}/{S['nulls_checked']} null checks pass (0 rows; testbed nulls at 1x, 4x and 16x). Leak check (no gold key appears in its hunt text): {'pass' if V['leak_check']['pass'] else 'FAIL'}. Queries and counts: gold_verification.json. Volume fingerprints: volume_levels.json.

{chr(10).join(rows)}

## Uncertain, owner to rule

- Scorer is more lenient than the pilot's host plus cmd_key rule. A gold item matches when any alternative key set appears in the concatenation of host, user and process_command_line of one finding (event_time excluded, so short numbers cannot match a timestamp), with host compared on first DNS label and skipped for items in tables with no host column (api, auth). Matching is one-to-one. This keeps prompts unchanged beyond ruling 2, but registry paths, file paths and IPs must be written by the analyst into process_command_line or user. Default taken before the freeze: the lenient score stays the primary score, and a strict score is reported alongside it, labeled secondary, where a gold item counts only if the key appears in process_command_line itself (not in user or host) and the finding's host matches on first DNS label for items whose table has a host column. Both appear in each episode's score block (recall and recall_strict) and in any summary. Rescoring the three smoke episodes offline gives identical lenient and strict results (A-P1 3 of 3 and 3 of 3, T-P2 0 of 2 and 0 of 2, A-N2 null), so the smoke run cannot yet show how far apart the two scores sit. Detail in PRE-FREEZE-NOTES-2026-12-08.md.
- Pilot gold was one key per hunt; these sets are k=1 to 6. T-P7 and T-P8 are k=1 by design (point-in-time and absence).
- Prompt wording says nothing about how to report non-process evidence, so low recall may partly measure format guessing. The smoke results show how much.
- Six APT29 items key to a string that also appears in other rows of the same table and host ({ambtxt}). Those extra rows are the same attacker activity as far as I checked the first rows, but I did not inspect every one.
- APT29 authentication and ps_script times ran 4 hours behind process, file and registry rows in the projected store. Re-derived and fixed before the freeze: the lag is a constant 4.000 hours (14,400 s), because Sysmon rows carry true UTC while Security and PowerShell rows carry only the collector's local EDT time, which the projection stored unconverted. Matching events (the monkey.png and accesschk.exe PowerShell activity seen in both process_creation and ps_script) differed by 14,399 s and 14,401 s before the fix and by 0.7 s and 1.0 s after it. The fix is applied where the store is loaded (harness.py connect and the build_hunts.py views), so the parquet files are untouched, and it shifts 297 authentication rows, 414 ps_script rows and 1 process_creation row. All 100 gold verification checks still pass and gold_verification.json is unchanged. Detail in PRE-FREEZE-NOTES-2026-12-08.md.
- The APT29 dropper path carries a Unicode override character that the store shows as mojibake, so the key is `3aka3.scr`. A-P6-a reuses the R3.md dropper item.
- A-P7 gold item a is `accesschk.exe`, which step 6.A of the published plan describes as a browser credential collector under a Sysinternals name, so the hunt text describes the behavior and not the tool name.
- A-N1 to A-N4 are absence of specific behaviors in a store that holds a real intrusion; they are not "no intrusion". Rejected candidates and the reason are under rejected_null_candidates in gold_verification.json (scheduled tasks: {F['apt29_taskcache_rows']} benign TaskCache rows; RDP, credential-tool names). A WMI-subscription null (0 hits) is a spare.
- Testbed nulls are empty by the generator's construction, not by nature. T-N1 excludes the bare token lsass (benign `lsass.exe` appears in {F['testbed_lsass_cmdline_rows']['1x']:,} command lines at 1x, {F['testbed_lsass_cmdline_rows']['16x']:,} at 16x). T-N2 uses names over 50 characters, and the longest in the data is {F['testbed_max_dns_query_len']['16x']}. A different seed could break them.
- Testbed positives run at 1x, 4x and 16x (8 hunts, 24 cells per trial); APT29 and nulls at 1x, per R3.md.
- The harness supports the no-data condition (`--conditions evidence,nodata`) because R3.md needs it for H4 and the flip metric; the smoke test did not exercise it. Checked before the freeze with three one-call agy episodes (A-P1 at 1x, A-N2 at 1x, T-P1 at 1x): each episode JSON records condition nodata, an empty tool_events list, void false and a scored result, and the stubbed void test confirms any logged tool event sets void. All three returned nothing_found with no findings, so the positives scored 0 recall and the null did not over-trigger. Detail in PRE-FREEZE-NOTES-2026-12-08.md.
- Containment wording (ruling 2) is a post-pilot change, so any H3 result carries that history.
"""
open("REVIEW-SHEET.md","w").write(doc)
