"""Local, append-only snapshots of environment metadata and project associations."""
from layout import site_dir
from pathlib import Path
import json
import secrets
import time
from urllib.parse import urlsplit

from discovery import save, load
from inventory import describe, packages
from research import runtime


def package_origins(env):
    """Keep build IDs and editable origins without credentials, query strings or downloaded files."""
    root = Path(env["path"])
    builds, direct = [], []
    if env["kind"] == "conda":
        for p in sorted((root / "conda-meta").glob("*.json")):
            if len(p.stem.rsplit("-", 2)) == 3:
                builds.append(p.stem)
    for p in sorted((site_dir(root)).glob("*.dist-info/direct_url.json")):
        data = json.loads(p.read_text(encoding="utf-8-sig"))
        url = urlsplit(data.get("url", ""))
        item = dict(distribution=p.parent.stem, scheme=url.scheme,
                    editable=data.get("dir_info", {}).get("editable", False))
        if url.hostname:
            item["host"] = url.hostname
        if url.scheme == "file" or url.hostname == "github.com":
            item["path"] = url.path
        if data.get("vcs_info"):
            item["commit"] = data["vcs_info"].get("commit_id")
        direct.append(item)
    return dict(condaBuilds=builds, directSources=direct)


def snapshot(env, folder, toolkit, reason, replacement=None, archive=None):
    entry = dict(key=secrets.token_hex(12), name=env["name"], id=env["id"], exe=env["exe"],
                 version=env["version"], path=str(folder), toolkit=toolkit,
                 reason=reason, time=int(time.time()))
    rows = packages(env)
    entry["runtime"] = runtime(env, rows)
    entry["environment"] = env["path"]
    entry["kind"] = env["kind"]
    if replacement:
        entry["replacement"] = replacement
    cfg = Path(env["path"]) / "pyvenv.cfg"
    settings = {}
    if cfg.is_file():
        for line in cfg.read_text(encoding="utf-8-sig", errors="replace").splitlines():
            name, _, value = line.partition("=")
            if name.strip().lower() in {"home","version","version_info","include-system-site-packages",
                                        "implementation","executable","uv","virtualenv"}:
                settings[name.strip()] = value.strip()
    saved = dict(**entry, packages=rows, venv=settings)
    if archive is not None:
        saved["archive"] = archive
    save("record-" + entry["key"] + ".json", saved)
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
    # A fresh CLI install may never have scanned this project. Preserve local
    # environments even when only the destination was in the index.
    local = []
    for name in (".venv","venv",".env","env"):
        candidate = folder / name
        if (candidate / "pyvenv.cfg").is_file():
            found = describe(candidate.resolve())
            if found:
                ws.known.add(found["path"])
                local.append(found)
    if local:
        for e in local:
            entry = snapshot(e, folder, "", reason)
        return entry
    previous = next((e for e in ws.data["envs"] if Path(e["project"]) == folder), fallback)
    if previous:
        return snapshot(previous, folder, "", reason)
