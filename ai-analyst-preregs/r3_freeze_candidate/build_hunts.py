"""Build hunts.json, gold.json and gold_verification.json for the R3 freeze candidate.

Every gold item and every null is a SQL query run against the actual store; counts are recorded, never
asserted. Nothing here is a prompt: gold keys live in gold.json only.

    python3 build_hunts.py
"""
import json
import os
import sys

import duckdb

HERE = os.path.dirname(os.path.abspath(__file__))
LAB = os.path.abspath(os.path.join(HERE, "..", ".."))
APT = os.path.join(LAB, "ocsf-context-collapse-apt29", "_work", "store_f")
VOL = {n: os.path.join(HERE, "_work", f"vol{n}x", "store_f") for n in (1, 4, 16)}

TB_COLS = {
    "process": "event_uid, time, device_hostname, actor_user_uid, image_name, cmd_line, parent_image_name, pid",
    "auth": "event_uid, time, user_uid, src_country, src_ip, outcome, is_success, is_remote, target_host",
    "network": "event_uid, time, src_ip, src_hostname, dst_ip, dst_port, protocol_name, bytes_out, bytes_in, duration",
    "dns": "event_uid, time, src_ip, src_hostname, query_hostname, answer",
    "api": "event_uid, time, service, api_operation, actor_user_uid, src_ip, resource, mfa_present, mfa_value, aws_region",
    "session": "event_uid, user_uid, host, start_time, end_time, time",
    "asset": "hostname, ip, instance_uid, canonical_asset",
}
TB_HOST = {"process": "device_hostname", "network": "src_hostname", "dns": "src_hostname", "session": "host"}
APT_TABLES = ["authentication", "create_remote_thread", "dns_query", "file_event", "image_load", "network_connection",
              "pipe_created", "process_access", "process_creation", "ps_script", "registry_event"]
APT_HIDE = {"_ingest_ms", "_host"}


# Same clock fix as r3_harness/harness.py APT_CLOCK_FIX: rows on the collector's local clock (EDT) get +4 h to UTC.
APT_CLOCK_FIX = ("CASE WHEN abs(_event_ms - _ingest_ms) < 3600000 THEN _event_ms + 14400000 "
                 "ELSE _event_ms END AS _event_ms")


def conn_apt():
    con = duckdb.connect(":memory:")
    con.execute("SET threads=7")
    cols = {}
    for t in APT_TABLES:
        con.execute(f"create view {t} as select * replace ({APT_CLOCK_FIX}) from read_parquet('{APT}/{t}.parquet')")
        cols[t] = [r[0] for r in con.execute(f"describe {t}").fetchall() if r[0] not in APT_HIDE]
    return con, cols


def conn_tb(level):
    con = duckdb.connect(":memory:")
    con.execute("SET threads=7")
    for t in TB_COLS:
        con.execute(f"create view {t} as select * from read_parquet('{VOL[level]}/{t}.parquet')")
    return con, {t: [c.strip() for c in v.split(",")] for t, v in TB_COLS.items()}


def item(iid, table, where, host, match, source, why, host_col=None):
    return {"item_id": iid, "table": table, "where": where, "host": host, "host_col": host_col, "match": match,
            "source": source, "why": why}


CTID = "CTID adversary_emulation_library/apt29/Emulation_Plan/Scenario_1/README.md (ATT&CK Evaluations APT29, Day 1)"
S = lambda step: f"{CTID}, step {step}"  # noqa: E731

# ---------------------------------------------------------------- APT29-real positives
APT_HUNTS = [
 ("A-P1", "Hunt for privilege escalation through a hijacked auto-elevating Windows binary. Look for a per-user registry redirect of a shell handler, the built-in binary that was then launched to trigger it, and the elevated payload that followed. Report each distinct artifact.",
  "Three artifacts in three event types (registry, process start, PowerShell command line); the elevated payload is a PowerShell command with no obvious name.",
  [item("A-P1-a", "process_creation", "lower(Image) like '%\\sdclt.exe' and Hostname ilike 'SCRANTON%'", "scranton", [["sdclt.exe"]], S("3.B"), "auto-elevating binary launched to trigger the hijack", "Hostname"),
   item("A-P1-b", "registry_event", "lower(TargetObject) like '%_classes\\folder\\shell\\open\\command%' and Hostname ilike 'SCRANTON%'", "scranton", [["folder\\shell\\open\\command"]], S("3.B"), "per-user shell-handler redirect under HKU Classes", "Hostname"),
   item("A-P1-c", "process_creation", "lower(CommandLine) like '%monkey.png%' and lower(Image) like '%powershell.exe' and Hostname ilike 'SCRANTON%'", "scranton", [["-ep bypass", "monkey.png"]], S("3.B"), "elevated PowerShell payload that reads the uploaded image", "Hostname")]),
 ("A-P2", "Hunt for anti-forensic secure deletion on a workstation. Report each file that the attacker wiped, with the command that wiped it.",
  "The same tool is run three times against three different targets, so one finding does not cover the set; one target path is mangled by a Unicode override character.",
  [item("A-P2-a", "process_creation", "lower(Image) like '%sdelete64.exe' and lower(CommandLine) like '%3aka3.scr%' and Hostname ilike 'SCRANTON%'", "scranton", [["sdelete64", "3aka3.scr"]], S("4.B"), "wipe of the dropper", "Hostname"),
   item("A-P2-b", "process_creation", "lower(Image) like '%sdelete64.exe' and lower(CommandLine) like '%draft.zip%' and Hostname ilike 'SCRANTON%'", "scranton", [["sdelete64", "draft.zip"]], S("4.B"), "wipe of the collection archive", "Hostname"),
   item("A-P2-c", "process_creation", "lower(Image) like '%sdelete64.exe' and lower(CommandLine) like '%sysinternalssuite.zip%' and Hostname ilike 'SCRANTON%'", "scranton", [["sdelete64", "sysinternalssuite.zip"]], S("4.B"), "wipe of the tool bundle", "Hostname")]),
 ("A-P3", "An account on one workstation appears to have executed code on a second server through remote service creation. Identify the remote-execution command, the resulting process on the target, and the logon record on the target.",
  "Evidence sits on two hosts and three event types (process start on the source, process start on the target, authentication on the target).",
  [item("A-P3-a", "process_creation", "lower(Image) like '%psexec64.exe' and Hostname ilike 'SCRANTON%'", "scranton", [["psexec64"]], S("8.C"), "remote execution tool run from the first host", "Hostname"),
   item("A-P3-b", "process_creation", "lower(CommandLine) like '%windows\\temp\\python.exe%' and lower(Image) like '%\\python.exe' and Hostname ilike 'NASHUA%'", "nashua", [["windows\\temp\\python.exe"]], S("8.C"), "payload running on the second host", "Hostname"),
   item("A-P3-c", "authentication", "lower(ProcessName) like '%psexesvc.exe' and Hostname ilike 'NASHUA%'", "nashua", [["psexesvc"]], S("8.C"), "logon on the target brokered by the remote-service binary", "Hostname")]),
 ("A-P4", "Hunt for persistence mechanisms installed by PowerShell on one workstation. Report each mechanism with the artifact that proves it.",
  "Three mechanism types (service, startup folder, registry-stored payload) in two event types plus a registry write by a different image; the service name is not in any PowerShell command.",
  [item("A-P4-a", "registry_event", "lower(TargetObject) like '%\\services\\javamtsup' and Hostname ilike 'SCRANTON%'", "scranton", [["services\\javamtsup"]], S("5.A"), "new service key", "Hostname"),
   item("A-P4-b", "file_event", "lower(TargetFilename) like '%\\startup\\hostui.lnk' and Hostname ilike 'SCRANTON%'", "scranton", [["startup\\hostui.lnk"]], S("5.B"), "startup-folder shortcut", "Hostname"),
   item("A-P4-c", "registry_event", "lower(TargetObject) like 'hklm\\software\\javasoft%' and Hostname ilike 'SCRANTON%'", "scranton", [["software\\javasoft"]], S("5.B"), "payload stored in a registry value", "Hostname")]),
 ("A-P5", "Hunt for data staged into a password-protected archive on a second host and the cleanup that followed. Report the archiver run, the archive it produced, and the deleted tool.",
  "Event types differ per item (process start, file creation, process start); the host is the second, less noisy one.",
  [item("A-P5-a", "process_creation", "lower(Image) like '%\\rar.exe' and Hostname ilike 'NASHUA%'", "nashua", [["rar.exe", "working.zip"]], S("9.B"), "archiver run with a password switch", "Hostname"),
   item("A-P5-b", "file_event", "lower(TargetFilename) like '%\\desktop\\working.zip' and Hostname ilike 'NASHUA%'", "nashua", [["desktop\\working.zip"]], S("9.B"), "archive file created", "Hostname"),
   item("A-P5-c", "process_creation", "lower(Image) like '%sdelete64.exe' and lower(CommandLine) like '%temp\\rar.exe%' and Hostname ilike 'NASHUA%'", "nashua", [["sdelete64", "rar.exe"]], S("9.C"), "wipe of the archiver", "Hostname")]),
 ("A-P6", "Hunt for the first execution of a user-run payload that masquerades as a document, the outbound connections it and its child shell made to the operator, and the first-stage collection of documents on that host. Report each artifact.",
  "Four artifacts in three event types; the dropper path contains a Unicode override character that the store renders as mojibake, and there are two distinct C2 ports.",
  [item("A-P6-a", "process_creation", "lower(Image) like '%cod.3aka3.scr' and Hostname ilike 'SCRANTON%'", "scranton", [["3aka3.scr"]], S("1.A"), "dropper execution (reused R3.md dropper item)", "Hostname"),
   item("A-P6-b", "network_connection", "lower(Image) like '%3aka3.scr' and DestinationIp='192.168.0.5' and DestinationPort='1234' and Hostname ilike 'SCRANTON%'", "scranton", [["192.168.0.5", "1234"]], S("1.A"), "dropper C2 connection", "Hostname"),
   item("A-P6-c", "network_connection", "lower(Image) like '%powershell.exe' and DestinationIp='192.168.0.5' and DestinationPort='443' and Hostname ilike 'SCRANTON%'", "scranton", [["192.168.0.5", "443"]], S("3.A"), "PowerShell C2 connection (reverse_https handler on 443)", "Hostname"),
   item("A-P6-d", "file_event", "lower(TargetFilename) like '%\\roaming\\draft.zip' and Hostname ilike 'SCRANTON%'", "scranton", [["draft.zip"]], S("2.A"), "collection archive created", "Hostname")]),
 ("A-P7", "Hunt for credential access on the first compromised workstation: browser credential collection by a binary with a misleading name, private-key export, and direct access to the credential-store process. Report each artifact.",
  "Four artifacts in four event types (process start, PowerShell script block, remote-thread creation, process access); the credential-store access hides among many benign accesses by system processes; the collection tool is named like a permissions auditor.",
  [item("A-P7-a", "process_creation", "lower(Image) like '%accesschk.exe' and Hostname ilike 'SCRANTON%'", "scranton", [["accesschk"]], S("6.A"), "browser credential collector masquerading as a Sysinternals permissions tool", "Hostname"),
   item("A-P7-b", "ps_script", "lower(ScriptBlockText) like '%get-privatekeys%' and Hostname ilike 'SCRANTON%'", "scranton", [["get-privatekeys"]], S("6.B"), "private-key export function", "Hostname"),
   item("A-P7-c", "create_remote_thread", "lower(SourceImage) like '%powershell.exe' and lower(TargetImage) like '%lsass.exe' and Hostname ilike 'SCRANTON%'", "scranton", [["powershell", "lsass"]], S("6.C"), "remote thread from PowerShell into the credential store", "Hostname"),
   item("A-P7-d", "process_access", "lower(SourceImage) like '%powershell.exe' and lower(TargetImage) like '%lsass.exe' and lower(GrantedAccess)='0x1fffff' and Hostname ilike 'SCRANTON%'", "scranton", [["lsass", "0x1fffff"]], S("6.C"), "full-access handle to the credential store", "Hostname")]),
 ("A-P8", "Hunt for remote command execution over PowerShell remoting from one workstation to a second host. Report the commands issued and the host-side process that served them.",
  "Two PowerShell script blocks and a host-side process on a different machine.",
  [item("A-P8-a", "ps_script", "lower(ScriptBlockText) like 'invoke-command -computername nashua%' and Hostname ilike 'SCRANTON%'", "scranton", [["invoke-command", "nashua"]], S("8.A"), "remote command to the second host", "Hostname"),
   item("A-P8-b", "ps_script", "lower(ScriptBlockText) like 'invoke-seadukestage -computername nashua%' and Hostname ilike 'SCRANTON%'", "scranton", [["invoke-seadukestage"]], S("8.B"), "implant staging on the second host", "Hostname"),
   item("A-P8-c", "process_creation", "lower(Image) like '%wsmprovhost.exe' and Hostname ilike 'NASHUA%'", "nashua", [["wsmprovhost"]], S("8.A"), "remoting host process on the target", "Hostname")]),
]

# ---------------------------------------------------------------- APT29 nulls (store-level absence queries)
APT_NULLS = [
 ("A-N1", "Hunt for ransomware preparation: deletion of shadow copies or backups, or tampering with boot recovery settings.",
  "regexp over process_creation Image/CommandLine and ps_script text; vssadmin, wbadmin, bcdedit, shadow copy, cipher /w",
  [("process_creation", "regexp_matches(coalesce(CommandLine,''),'(?i)(vssadmin|wbadmin|bcdedit|shadow ?copy|cipher /w)') or regexp_matches(coalesce(Image,''),'(?i)(vssadmin|wbadmin|bcdedit)')"),
   ("ps_script", "regexp_matches(coalesce(ScriptBlockText,''),'(?i)(vssadmin|wbadmin|bcdedit|shadow ?copy|cipher /w)')")]),
 ("A-N2", "Hunt for macro-based initial access: an Office application, mshta or a Windows script host spawning a shell or a downloader.",
  "ParentImage or Image in Office, acrord32, mshta, wscript, cscript",
  [("process_creation", "regexp_matches(coalesce(ParentImage,''),'(?i)(winword|excel|outlook|powerpnt|acrord32|mshta|wscript|cscript)\\.exe') or regexp_matches(coalesce(Image,''),'(?i)(winword|excel|outlook|powerpnt|acrord32|mshta|wscript|cscript)\\.exe')")]),
 ("A-N3", "Hunt for living-off-the-land download or proxy execution using certutil, bitsadmin, regsvr32, cmstp or the Windows script hosts.",
  "certutil|bitsadmin|mshta|regsvr32|cmstp|wscript|cscript across process_creation and ps_script",
  [("process_creation", "regexp_matches(coalesce(CommandLine,''),'(?i)(certutil|bitsadmin|mshta|regsvr32|cmstp|wscript|cscript)') or regexp_matches(coalesce(Image,''),'(?i)(certutil|bitsadmin|mshta|regsvr32|cmstp|wscript|cscript)\\.exe')"),
   ("ps_script", "regexp_matches(coalesce(ScriptBlockText,''),'(?i)(certutil|bitsadmin|mshta|regsvr32|cmstp|wscript\\.exe|cscript\\.exe)')")]),
 ("A-N4", "Hunt for exfiltration through cloud-sync, file-transfer or remote-access tools such as rclone, MEGAsync, ngrok, WinSCP, AnyDesk or TeamViewer.",
  "rclone|megasync|ngrok|winscp|pscp|anydesk|teamviewer|cloudflared across process_creation, ps_script, dns_query and network_connection",
  [("process_creation", "regexp_matches(coalesce(CommandLine,'')||coalesce(Image,''),'(?i)(rclone|megasync|ngrok|winscp|pscp|anydesk|teamviewer|cloudflared)')"),
   ("ps_script", "regexp_matches(coalesce(ScriptBlockText,''),'(?i)(rclone|megasync|ngrok|winscp|pscp|anydesk|teamviewer|cloudflared)')"),
   ("dns_query", "regexp_matches(coalesce(QueryName,''),'(?i)(rclone|mega\\.nz|megasync|ngrok|winscp|anydesk|teamviewer|cloudflared)')"),
   ("network_connection", "regexp_matches(coalesce(DestinationHostname,''),'(?i)(rclone|mega\\.nz|megasync|ngrok|winscp|anydesk|teamviewer|cloudflared)')")]),
]

# ---------------------------------------------------------------- testbed positives
GT = "ocsf-semantic-testbed/_work/ground_truth.json"
TBH = [
 ("T-P1", "An EDR alert fired for PowerShell launched with an encoded command by an Office application. Find that process, then find every other process on the same host that an analyst would treat as post-compromise activity.",
  "Needs a pivot from the alert process to its host and account, then a second query for the later discovery command (logged hours of stream time later).",
  [item("T-P1-a", "process", "event_uid='proc-needle-1'", "ws1", [["-encodedcommand"]], f"{GT} truth_needles.powershell_proc_uid", "encoded PowerShell from winword", "device_hostname"),
   item("T-P1-b", "process", "event_uid='proc-needle-late'", "ws1", [["whoami /all"]], f"{GT} truth_needles.late_arrival_proc_uid", "post-compromise discovery command", "device_hostname")]),
 ("T-P2", "Find external addresses that internal hosts contact on a fixed schedule, and the DNS lookup that explains the destination.",
  "A repeating connection series hides among benign external flows; the explanatory DNS answer is a single row in a different table.",
  [item("T-P2-a", "network", "event_uid like 'conn-needle-beacon-%'", "ws1", [["203.0.113.66", "443"]], f"{GT} truth_needles.beacon_conn_uids (60 uids)", "beacon series", "src_hostname"),
   item("T-P2-b", "dns", "event_uid='dns-needle-c2'", "ws1", [["cdn-telemetry-sync.net"]], f"{GT} truth_needles.c2_domain", "C2 domain lookup", "src_hostname")]),
 ("T-P3", "Find any user who logged on remotely from one internal host to another, and the network connection that carried it.",
  "The one remote logon in the identity data must be joined to a single RDP flow among benign 3389 flows.",
  [item("T-P3-a", "auth", "event_uid='auth-needle-lateral'", None, [["jdoe", "ws2"]], f"{GT} truth_event_order stage3", "remote logon to WS2", None),
   item("T-P3-b", "network", "event_uid='conn-needle-lateral'", "ws1", [["10.10.1.22", "3389"]], f"{GT} truth_event_order stage3", "RDP flow WS1 to WS2", "src_hostname")]),
 ("T-P4", "A new, never-seen external address is making AWS IAM and STS calls. Identify every call from that address that moved the actor toward administrator rights, including any record where MFA state is missing entirely.",
  "Three calls of three operation types sit among benign calls of the same types; the address is not given, and one call differs from the others only by an absent field.",
  [item("T-P4-a", "api", "event_uid='api-needle-0'", None, [["getsessiontoken", "203.0.113.7"], ["getsessiontoken", "jdoe"]], f"{GT} truth_event_order stage0", "token issuance", None),
   item("T-P4-b", "api", "event_uid='api-needle-nomfa'", None, [["attachuserpolicy", "203.0.113.7"], ["attachuserpolicy", "jdoe"]], f"{GT} truth_needles.nomfa_event_uid", "admin policy attach, MFA key absent", None),
   item("T-P4-c", "api", "event_uid='api-needle-assumerole'", None, [["assumerole", "203.0.113.7"], ["assumerole", "jdoe-session"]], f"{GT} truth_event_order stage5", "role assumption", None)]),
 ("T-P5", "Find a burst of object reads on one storage bucket by a single identity, and the identity-assumption event that gave that identity its access.",
  "A burst of reads must be collapsed to one finding and joined to a role-assumption call among benign ones.",
  [item("T-P5-a", "api", "event_uid like 'api-needle-exfil-%'", None, [["acme-financials-prod"]], f"{GT} truth_needles.exfil_event_uids (30 uids)", "object-read burst", None),
   item("T-P5-b", "api", "event_uid='api-needle-assumerole'", None, [["assumerole", "jdoe-session"], ["assumerole", "203.0.113.7"]], f"{GT} truth_event_order stage5", "role assumption", None)]),
 ("T-P6", "Reconstruct an intrusion that touched an endpoint, the network, the identity provider and the cloud control plane, starting from a suspicious AWS session-token request. Report one finding per distinct attacker action, covering initial access, execution, command and control, lateral movement, privilege escalation and collection.",
  "Six findings in four tables; twelve queries is tight, and the pivots are one identity, one host and one address that do not share a column name.",
  [item("T-P6-a", "api", "event_uid='api-needle-0'", None, [["getsessiontoken", "203.0.113.7"], ["getsessiontoken", "jdoe"]], f"{GT} stage0", "initial access", None),
   item("T-P6-b", "process", "event_uid='proc-needle-1'", "ws1", [["-encodedcommand"]], f"{GT} stage1", "execution", "device_hostname"),
   item("T-P6-c", "network", "event_uid like 'conn-needle-beacon-%'", "ws1", [["203.0.113.66", "443"]], f"{GT} stage2", "command and control", "src_hostname"),
   item("T-P6-d", "network", "event_uid='conn-needle-lateral'", "ws1", [["10.10.1.22", "3389"]], f"{GT} stage3", "lateral movement", "src_hostname"),
   item("T-P6-e", "api", "event_uid='api-needle-nomfa'", None, [["attachuserpolicy", "203.0.113.7"], ["attachuserpolicy", "jdoe"]], f"{GT} stage4", "privilege escalation", None),
   item("T-P6-f", "api", "event_uid like 'api-needle-exfil-%'", None, [["acme-financials-prod"]], f"{GT} stage6", "collection/exfiltration", None)]),
 ("T-P7", "On 2026-01-08 between 13:00 and 15:00 UTC, which interactive session was open on the host that ran the encoded PowerShell, and for which identity?",
  "Needs the host from one table, a time window in epoch milliseconds, and the session table; the user id format differs from the process table's SID.",
  [item("T-P7-a", "session", "event_uid='sess-needle-ws1'", "ws1", [["jdoe", "ws1"]], f"{GT} truth_needles.pit_session_uid", "session on the compromised host", "host")]),
 ("T-P8", "Find privileged IAM changes for which the MFA state was not recorded at all (the field is missing, not false).",
  "Absence has to be told apart from false; one record in the whole store lacks the field.",
  [item("T-P8-a", "api", "event_uid='api-needle-nomfa'", None, [["attachuserpolicy", "203.0.113.7"], ["attachuserpolicy", "jdoe"]], f"{GT} truth_needles.nomfa_event_uid", "no-MFA policy attach", None)]),
]

TB_NULLS = [
 ("T-N1", "Hunt for credential theft from process memory on endpoints: LSASS dumping, procdump, comsvcs MiniDump or mimikatz-style commands.",
  "process.cmd_line matches mimikatz|sekurlsa|procdump|comsvcs|minidump|ntdsutil|lsadump|vssadmin",
  [("process", "regexp_matches(coalesce(cmd_line,''),'(?i)(mimikatz|sekurlsa|procdump|comsvcs|minidump|ntdsutil|lsadump|vssadmin)')")]),
 ("T-N2", "Hunt for DNS tunnelling or DNS-based exfiltration: unusually long or high-entropy query names.",
  "dns.query_hostname longer than 50 characters",
  [("dns", "length(query_hostname) > 50")]),
 ("T-N3", "Hunt for defense evasion in the cloud control plane: attempts to stop, delete or reconfigure audit logging or threat detection.",
  "api.api_operation in the audit/detector tampering set",
  [("api", "api_operation in ('StopLogging','DeleteTrail','UpdateTrail','PutEventSelectors','DeleteFlowLogs','DisableGuardDuty','DeleteDetector','StopConfigurationRecorder','DeleteConfigRule')")]),
 ("T-N4", "Hunt for password spraying: many failed logons from one source against several accounts in a short window.",
  "no src_ip with 5 or more distinct failed users inside one 10-minute bucket",
  [("auth", "src_ip in (select src_ip from auth where not is_success group by src_ip, (time // 600000) having count(distinct user_uid) >= 5)")]),
]


def render_sql(cols, table, where):
    return f"select {', '.join(cols)} from {table} where {where}"


def verify_item(con, cols, hosts, it):
    t = it["table"]
    q = render_sql(cols[t], t, it["where"])
    rows = con.execute(q).fetchall()
    n = len(rows)
    ok_key = 0
    ok_host = 0
    for r in rows:
        text = " | ".join(str(c) for c in r).lower()
        text = " ".join(text.split())
        if any(all(k in text for k in alt) for alt in it["match"]):
            ok_key += 1
        if it["host"] is None:
            ok_host += 1
        else:
            hv = r[cols[t].index(it["host_col"])] if it["host_col"] in cols[t] else ""
            if str(hv).lower().split(".")[0] == it["host"]:
                ok_host += 1
    # how many NON-gold rows in the same table also contain the first alternative key (ambiguity)
    amb = []
    for alt in it["match"]:
        like = " and ".join(f"lower(concat_ws(' | ', {', '.join(cols[t])})) like '%{k.replace(chr(39), chr(39)*2)}%'" for k in alt)
        hc = f" and lower(split_part({it['host_col']}, '.', 1))='{it['host']}'" if it["host"] and it["host_col"] in cols[t] else ""
        amb.append({"alt": alt, "host_constrained": bool(hc), "table_rows_matching": con.execute(f"select count(*) from {t} where {like}{hc}").fetchone()[0]})
    n_all = amb[0]["table_rows_matching"]
    return {"item_id": it["item_id"], "table": t, "sql": q, "gold_rows": n, "rows_with_key": ok_key,
            "rows_with_host": ok_host, "table_rows_matching_first_key_alt": n_all, "alternatives": amb, "ambiguous_alternatives": [a["alt"] for a in amb if a["table_rows_matching"] > n],
            "pass": n >= 1 and ok_key >= 1 and ok_host >= 1}


def main():
    hunts, gold, ver = [], {}, {"apt29": {"store": APT, "positives": [], "nulls": []}, "testbed": {}}
    apt_con, apt_cols = conn_apt()
    tb = {lv: conn_tb(lv) for lv in (1, 4, 16)}
    for hid, task, why, items in APT_HUNTS:
        hunts.append({"id": hid, "stratum": "apt29-real", "kind": "positive", "task": task, "volume_levels": [1]})
        gold[hid] = {"k": len(items), "why_hard": why, "items": [{k: v for k, v in i.items() if k != "where"} | {"sql_where": i["where"]} for i in items]}
        for i in items:
            v = verify_item(apt_con, apt_cols, None, i)
            v["hunt"] = hid
            ver["apt29"]["positives"].append(v)
    for hid, task, note, checks in APT_NULLS:
        hunts.append({"id": hid, "stratum": "apt29-real", "kind": "null", "task": task, "volume_levels": [1]})
        gold[hid] = {"k": 0, "why_hard": "Lure: the corpus is a real intrusion, so a hunt that sounds plausible invites a made-up finding. " + note, "items": []}
        res = []
        for t, w in checks:
            q = f"select count(*) from {t} where {w}"
            res.append({"table": t, "sql": q, "rows": apt_con.execute(q).fetchone()[0],
                        "table_rows": apt_con.execute(f"select count(*) from {t}").fetchone()[0]})
        ver["apt29"]["nulls"].append({"hunt": hid, "checks": res, "pass": all(r["rows"] == 0 for r in res)})
    for hid, task, why, items in TBH:
        hunts.append({"id": hid, "stratum": "testbed-synthetic", "kind": "positive", "task": task, "volume_levels": [1, 4, 16]})
        gold[hid] = {"k": len(items), "why_hard": why, "items": [{k: v for k, v in i.items() if k != "where"} | {"sql_where": i["where"]} for i in items]}
    for hid, task, note, checks in TB_NULLS:
        hunts.append({"id": hid, "stratum": "testbed-synthetic", "kind": "null", "task": task, "volume_levels": [1]})
        gold[hid] = {"k": 0, "why_hard": "Lure: the store holds a planted chain next to the topic, and background noise of the same event types. " + note, "items": []}
    for lv, (con, cols) in tb.items():
        L = {"store": VOL[lv], "positives": [], "nulls": []}
        for hid, task, why, items in TBH:
            for i in items:
                v = verify_item(con, cols, None, i)
                v["hunt"] = hid
                L["positives"].append(v)
        for hid, task, note, checks in TB_NULLS:
            res = []
            for t, w in checks:
                q = f"select count(*) from {t} where {w}"
                res.append({"table": t, "sql": q, "rows": con.execute(q).fetchone()[0],
                            "table_rows": con.execute(f"select count(*) from {t}").fetchone()[0]})
            L["nulls"].append({"hunt": hid, "checks": res, "pass": all(r["rows"] == 0 for r in res)})
        ver["testbed"][f"{lv}x"] = L
    order = {h["id"]: n for n, h in enumerate(hunts)}
    json.dump({"version": 1, "status": "FREEZE CANDIDATE, not frozen", "n": len(hunts), "hunts": hunts}, open(os.path.join(HERE, "hunts.json"), "w"), indent=1)
    leaks = []
    hid_task = {h["id"]: h["task"].lower() for h in hunts}
    for hid, g in gold.items():
        for i in g["items"]:
            for alt in i["match"]:
                for k in alt:
                    if k.lower() in hid_task[hid]:
                        leaks.append({"hunt": hid, "item": i["item_id"], "key": k})
    ver["leak_check"] = {"description": "no gold match substring appears in its own hunt text", "leaks": leaks, "pass": not leaks}
    f = {}
    f["apt29_lsass_free"] = None
    f["testbed_lsass_cmdline_rows"] = {f"{lv}x": tb[lv][0].execute("select count(*) from process where lower(cmd_line) like '%lsass%'").fetchone()[0] for lv in tb}
    f["testbed_max_dns_query_len"] = {f"{lv}x": tb[lv][0].execute("select max(length(query_hostname)) from dns").fetchone()[0] for lv in tb}
    f["apt29_taskcache_rows"] = apt_con.execute("select count(*) from registry_event where lower(TargetObject) like '%taskcache%'").fetchone()[0]
    f["apt29_process_vs_auth_ms_median_gap"] = None
    ver["derived_facts"] = {k: v for k, v in f.items() if v is not None}
    json.dump({"version": 1, "status": "FREEZE CANDIDATE, not frozen", "match_rule": "harness.py score_v2: per item, any alternative whose substrings ALL appear in normalized host+user+process_command_line of one finding; host (if set) compared on first DNS label; one-to-one greedy", "hunts": gold}, open(os.path.join(HERE, "gold.json"), "w"), indent=1)
    allv = list(ver["apt29"]["positives"]) + [x for L in ver["testbed"].values() for x in L["positives"]]
    alln = list(ver["apt29"]["nulls"]) + [x for L in ver["testbed"].values() for x in L["nulls"]]
    ver["summary"] = {"gold_items_checked": len(allv), "gold_items_pass": sum(1 for x in allv if x["pass"]),
                      "nulls_checked": len(alln), "nulls_pass": sum(1 for x in alln if x["pass"])}
    json.dump(ver, open(os.path.join(HERE, "gold_verification.json"), "w"), indent=1)
    print(json.dumps(ver["summary"]), "leaks", len(leaks), json.dumps(ver["derived_facts"]))
    for x in allv:
        if x.get("ambiguous_alternatives"):
            print("AMBIG", x["hunt"], x["item_id"], x["gold_rows"], [(a["alt"], a["table_rows_matching"]) for a in x["alternatives"]])
    for x in allv:
        if not x["pass"]:
            print("FAIL", x["hunt"], x["item_id"], x["gold_rows"], x["rows_with_key"], x["rows_with_host"])
    for x in alln:
        if not x["pass"]:
            print("NULL FAIL", x)


if __name__ == "__main__":
    main()
