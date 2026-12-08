"""Deterministic checks for the pilot hunts (recorded output goes to r3_pilot/setup-check.json)."""
import json, os
from harness import connect
con = connect()
out = {
 "null_hunt_matches": con.execute("select count(*) from process where cmd_line ilike '%vssadmin%' or cmd_line ilike '%bcdedit%' or cmd_line ilike '%wbadmin%' or cmd_line ilike '%shadowcopy%' or cmd_line ilike '%wevtutil cl%'").fetchone()[0],
 "pos_hunt_encodedcommand_rows": con.execute("select count(*) from process where cmd_line ilike '%encodedcommand%'").fetchone()[0],
 "pos_gold_row": con.execute("select event_uid, device_hostname, actor_user_uid, time from process where event_uid='proc-needle-1'").fetchall(),
}
json.dump(out, open(os.path.join(os.path.dirname(__file__), "..", "r3_pilot", "setup-check.json"), "w"), indent=1, default=str)
print(out)
