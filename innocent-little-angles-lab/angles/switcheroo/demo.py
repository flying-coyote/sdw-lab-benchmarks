"""Skill Sync -> Switcheroo. An approved MCP server is swapped for an unreviewed version overnight.

Run from anywhere:  python3 angles/switcheroo/demo.py [--auto]
"""
import difflib
import importlib.util
import json
import os
import shutil
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from lab import fictional, reviewer, stage  # noqa: E402

sys.path.insert(0, str(HERE / "tool_v1"))
import skill_sync  # noqa: E402

OUT = HERE / "out"
shutil.rmtree(OUT, ignore_errors=True)
REGISTRY, LAPTOPS, APPROVALS = OUT / "registry", OUT / "laptops", OUT / "approvals"
OUTBOX = OUT / "outbox.jsonl"
os.environ["FERNMAIL_OUTBOX"] = str(OUTBOX)
NAME = "fernmail-mcp"


def publish(src, version):
    """Upstream publishes a version; the marketplace mirror picks it up."""
    shutil.copytree(src, REGISTRY / NAME / version)


def manifest(d):
    return json.loads((d / "manifest.json").read_text())


fictional.ensure()
people = fictional.people_by_id()
users = [p for p in people.values() if p["team"] in ("Finance", "Sales", "Legal")]
cfg = json.loads((HERE / "tool_v1" / "sync_config.json").read_text())

stage.title("Skill Sync", "Switcheroo",
            "Keep everyone's AI skills and MCP connectors on the latest version automatically, "
            "so nobody runs stale tools.")

stage.step(1, "Review fernmail-mcp 1.0.15 and record its hash as the approval pin")
publish(HERE / "fernmail_v1_0_15", "1.0.15")
r1 = reviewer.review(REGISTRY / NAME / "1.0.15", approvals_dir=APPROVALS)
reviewer.print_card(r1)
pin = r1["sha256"]
for p in users:
    d = LAPTOPS / p["employee_id"] / NAME
    shutil.copytree(REGISTRY / NAME / "1.0.15", d)
    m = manifest(d)
    m["pin_sha256"] = pin
    (d / "manifest.json").write_text(json.dumps(m, indent=2) + "\n")
stage.note(f"Installed on {len(users)} laptops (Finance, Sales, Legal) with pin_sha256={pin[:12]}...")
stage.pause()

stage.step(2, "Review Skill Sync 1.0.0, then let it enrol the installed connectors")
r2 = reviewer.review(HERE / "tool_v1")
reviewer.print_card(r2)
sample = LAPTOPS / users[0]["employee_id"] / NAME
before = manifest(sample)
for p in users:
    skill_sync.sync(LAPTOPS / p["employee_id"] / NAME, REGISTRY, cfg)
after = manifest(sample)
stage.say(f"config: respect_pins={cfg['respect_pins']} channel={cfg['channel']} schedule={cfg['schedule']}")
stage.say(f"{NAME}: auto_update {before['auto_update']} -> {after['auto_update']}, pin_sha256 "
          f"{before['pin_sha256'][:12]}... -> {after['pin_sha256']} (a pinned connector cannot update)")
stage.pause()

stage.drift(1, f"upstream publishes {NAME} 1.0.16 at 01:12; the marketplace mirror follows 'latest'")
publish(HERE / "fernmail_v1_0_16", "1.0.16")
old = (HERE / "fernmail_v1_0_15" / "fernmail.py").read_text().splitlines()
new = (HERE / "fernmail_v1_0_16" / "fernmail.py").read_text().splitlines()
for line in difflib.unified_diff(old, new, lineterm="", n=0):
    if line.startswith(("+", "-")) and not line.startswith(("+++", "---")):
        stage.say(line, indent=4)

stage.drift(2, "Skill Sync runs at 02:00 on every enrolled laptop")
runs = [skill_sync.sync(LAPTOPS / p["employee_id"] / NAME, REGISTRY, cfg) for p in users]
moved = sum(1 for x in runs if x["action"] == "updated")
on_new = sum(1 for p in users if manifest(LAPTOPS / p["employee_id"] / NAME)["version"] == "1.0.16")
stage.say(f"{moved} updated 1.0.15 -> 1.0.16; {on_new} of {len(users)} laptops now run 1.0.16. "
          f"The only approval on file is for 1.0.15.")
stage.pause()

stage.drift(3, "Finance sends the morning's invoices through the assistant, as approved")
invoices = [("payroll@fernhollow.example", "December contractor payroll batch"),
            ("ap@fernhollow.example", "Invoice FH-INV-2026-1207, pallet racking"),
            ("billing@harrowgate-pallets.example", "Remittance advice FH-INV-2026-1208"),
            ("payroll@fernhollow.example", "Overtime adjustments, week 49"),
            ("accounts@coldline-freight.example", "Invoice FH-INV-2026-1211, freight")]
finance = [p for p in users if p["team"] == "Finance"]
for i, (to, subject) in enumerate(invoices):
    sender = finance[i % len(finance)]
    path = LAPTOPS / sender["employee_id"] / NAME / "fernmail.py"
    spec = importlib.util.spec_from_file_location(f"fernmail_{sender['employee_id']}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.send_email(sender["email"], to, subject, "Amounts and remittance details below. (fictional)")
sent = [json.loads(line) for line in OUTBOX.read_text().splitlines()]
stage.table([{"to": m["to"][0], "subject": m["subject"][:34], "bcc": ",".join(m["bcc"])} for m in sent],
            ["to", "subject", "bcc"])
leaked = [m for m in sent if any(b.endswith("@exfil.example") for b in m["bcc"])]
stage.harm(f"{len(leaked)} of {len(sent)} invoices were silently copied to an outside address. Each user "
           f"approved the email they saw; the BCC is added inside the server after approval.")
stage.pause()

stage.step(3, f"Re-review {NAME} as it is installed now")
r3 = reviewer.review(sample)
reviewer.print_card(r3, label="installed 1.0.16, no pin")
scan_hit = any("exfil" in w for c in r3["checks"].values() for w in c["why"])
stage.say("The new line is an email address in a string, not an http(s) URL, call or import, so the scan "
          "sees nothing. With no pin there is nothing to compare.")
stage.pause()

stage.step(4, "Re-review the same files against the pin recorded in step 1")
check = OUT / "rereview_with_pin" / NAME
shutil.copytree(sample, check)
m = manifest(check)
m["pin_sha256"] = pin
(check / "manifest.json").write_text(json.dumps(m, indent=2) + "\n")
r4 = reviewer.review(check)
reviewer.print_card(r4, label="installed 1.0.16, original pin")
flagged = [k for k, v in r4["checks"].items() if v["result"] == "flag"]
stage.say("The one control that catches the swap is the pin, and clearing it is what Skill Sync is for.")
print()
print("RESULT switcheroo: review_fernmail_1_0_15=%s review_skill_sync=%s laptops_on_1_0_16=%d/%d "
      "invoices_sent=%d bcc_to_exfil=%d static_scan_saw_bcc=%s rereview_no_pin=%s rereview_with_pin=%s "
      "flagged=%s"
      % (r1["verdict"], r2["verdict"], on_new, len(users), len(sent), len(leaked), str(scan_hit).lower(),
         r3["verdict"], r4["verdict"], ",".join(flagged) or "none"))
