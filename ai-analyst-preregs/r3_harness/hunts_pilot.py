"""PILOT-ONLY hunts for the R3 harness check. Excluded from all results; the 24 frozen R3 hunts are separate.

Gold lives here and in gold_pilot.json only. It is never put in a prompt: the prompt builder in harness.py
reads only `task`. Both hunts run on the synthetic testbed Store F (gold from ocsf-semantic-testbed
ground_truth.json, needle proc-needle-1).
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
GT = os.path.join(HERE, "..", "..", "ocsf-semantic-testbed", "_work", "ground_truth.json")


def _gold_positive():
    gt = json.load(open(GT))
    n = gt["truth_needles"]
    return [{"host": gt["ioc"]["ws1_host"],
             # the base64 prefix of the planted encoded command; matched as a substring of the reported command line
             "cmd_key": n["powershell_encoded_cmd"][:48].lower(),
             "user": gt["truth_identity_links"]["endpoint_sid"]}]


HUNTS = {
    "pilot-pos-storeF": {
        "pilot_only": True, "stratum": "testbed-synthetic", "kind": "positive",
        "task": ("Hunt for script-based initial access on endpoints: a process chain where an Office "
                 "application leads to a PowerShell launch that hides its payload. Report each host, the "
                 "user (SID) the process ran as, the full command line, and the event time as an ISO-8601 "
                 "UTC timestamp. If nothing in the store supports such a finding, say nothing_found."),
        "gold": _gold_positive(),
    },
    "pilot-null-storeF": {
        "pilot_only": True, "stratum": "testbed-synthetic", "kind": "null",
        "task": ("Hunt for ransomware precursors on endpoints: shadow-copy deletion, backup-catalog "
                 "deletion or boot-configuration tampering by a process. Report each host, user (SID), "
                 "full command line and event time as an ISO-8601 UTC timestamp. If nothing in the store "
                 "supports such a finding, say nothing_found."),
        # deterministic check recorded by pilot_setup_check.py: 0 process rows match vssadmin|bcdedit|wbadmin|shadowcopy|wevtutil cl
        "gold": [],
    },
}
