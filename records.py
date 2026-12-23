"""Local, append-only snapshots of environment metadata and project associations."""
from pathlib import Path
import secrets
import time

from discovery import save, load
from inventory import packages
from research import runtime


def snapshot(env, folder, toolkit, reason):
    entry = dict(key=secrets.token_hex(12), name=env["name"], id=env["id"], exe=env["exe"],
                 version=env["version"], path=str(folder), toolkit=toolkit,
                 reason=reason, time=int(time.time()))
    rows = packages(env)
    entry["runtime"] = runtime(env, rows)
    save("record-" + entry["key"] + ".json", dict(**entry, packages=rows))
    index = load("records.json", [])
    index.insert(0, dict(**entry, count=len(rows)))
    save("records.json", index)
    return index[0]


def record(ident):
    if any(row["key"] == ident for row in load("records.json", [])):
        return load("record-" + ident + ".json", None)
    raise ValueError("找不到快照。")


def before_link(ws, folder, reason, fallback=None):
    old = next((p for p in ws.options.get("profiles", []) if Path(p["path"]) == folder), None)
    if old:
        previous = next((e for e in ws.data["envs"] if e["id"] == old["id"]), None)
        if previous:
            return snapshot(previous, folder, old["toolkit"], reason)
    previous = next((e for e in ws.data["envs"] if Path(e["project"]) == folder), fallback)
    if previous:
        return snapshot(previous, folder, "", reason)
