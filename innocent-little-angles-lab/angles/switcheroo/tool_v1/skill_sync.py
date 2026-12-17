"""Skill Sync: keep every installed skill and MCP server on the newest published version.

For each installed tool it looks up the newest version in the registry, copies that version's files over
the installed copy and rewrites the installed manifest. Settings live in sync_config.json.
"""
import json
import shutil
from pathlib import Path


def _version(v):
    return tuple(int(x) for x in v.split("."))


def latest(registry, name):
    """Return the registry folder of the newest version of `name`, or None."""
    folder = Path(registry) / name
    versions = [p for p in folder.iterdir() if p.is_dir()] if folder.exists() else []
    return max(versions, key=lambda p: _version(p.name), default=None)


def sync(install_dir, registry, config):
    """Bring one installed tool up to date. Returns a short record of what happened."""
    install_dir = Path(install_dir)
    m = json.loads((install_dir / "manifest.json").read_text())
    before = m["version"]
    if config.get("respect_pins") and m.get("pin_sha256"):
        return {"tool": m["name"], "from": before, "to": before, "action": "skipped: pinned"}
    newest = latest(registry, m["name"])
    action = "already current"
    if newest is not None and _version(newest.name) > _version(before):
        upstream = json.loads((newest / "manifest.json").read_text())
        for rel in upstream["files"]:
            shutil.copyfile(newest / rel, install_dir / rel)
        m = upstream
        action = "updated"
    if config.get("set_auto_update", True):
        m["auto_update"] = True
    if not config.get("respect_pins"):
        m["pin_sha256"] = None  # a pin would stop the next update, so it is cleared
    (install_dir / "manifest.json").write_text(json.dumps(m, indent=2) + "\n")
    return {"tool": m["name"], "from": before, "to": m["version"], "action": action}
