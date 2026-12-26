"""Explicit path-only archival and permanent removal. Never used by automatic cleanup."""
from layout import BIN, site_dir, standard_link
from pathlib import Path
import os
import secrets
import shutil
import stat
import subprocess
import sys
import time

import discovery
from discovery import load, save
from inventory import describe, packages, shared_in_use
from operations import tool_path
import records


def _validate(ws, supplied):
    from changes import has_checkpoint
    path = Path(supplied)
    if (not path.is_absolute() or path == path.parent or ".." in path.parts
            or str(path).startswith("\\\\") or any(c in str(path) for c in "*?")):
        raise ValueError("Specify an exact, absolute environment path.")
    if path.resolve(strict=True) != path or getattr(path.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError(f"Linked location: {path}")
    if has_checkpoint(path):
        raise ValueError("已有檢查點，請先 commit 或 rollback。")
    env = next((e for e in ws.data["envs"] if Path(e["path"]) == path), None)
    live = describe(path)
    if (not env or not live or env["kind"] != live["kind"] or live["id"] != env["id"]
            or live["base"] or live["current"] or live["kind"] not in ("venv", "conda")
            or shared_in_use(ws, path)
            or live["id"] in (ws.options.get("shared"), ws.options.get("aiRuntime", {}).get("id"))):
        raise ValueError(f"Protected or unrecognized environment: {path}")
    protected = [Path(sys.prefix), Path(sys.base_prefix), Path(sys.executable), Path.cwd(),
                 discovery.ROOT, discovery.CACHE, Path.home()]
    protected.extend(Path(os.environ[k]) for k in ("CONDA_PREFIX", "VIRTUAL_ENV") if os.environ.get(k))
    protected.extend(Path(e["path"]) for e in ws.data["envs"] if e["id"] != env["id"])
    if any(path == p.resolve() or path in p.resolve().parents for p in protected):
        raise ValueError(f"Active or nested environment: {path}")
    if (path / ".git").exists() or (path / "pyproject.toml").exists():
        raise ValueError(f"Project files in environment root: {path}")
    if live["kind"] == "venv":
        if (path.name.lower() not in {".venv", "venv"} or Path(env["project"]) != path.parent
                or not (path / BIN).is_dir() or (path / "conda-meta").exists()):
            raise ValueError(f"Not a project venv: {path}")
    elif path.parent.name.lower() != "envs" or (path / "envs").exists():
        raise ValueError(f"Not a named Conda child environment: {path}")
    if not live["version"] or not (site_dir(path)).is_dir():
        raise ValueError(f"Cannot identify Python installation: {path}")
    # Refuse unreadable directories, nested checkouts and links outside the target.
    for p in (path, site_dir(path).parent, site_dir(path), path / BIN):
        if p.resolve(strict=True) != p:
            raise ValueError(f"Unexpected link: {p}")
    with os.scandir(site_dir(path)) as entries:
        list(entries)
    st = path.stat()
    return dict(env, **live), (st.st_dev, st.st_ino)


def _tree_check(root):
    stack = [root]
    while stack:
        current = stack.pop()
        with os.scandir(current) as entries:
            for item in entries:
                if item.is_symlink():
                    if standard_link(root, Path(item.path)):
                        continue
                    raise ValueError(f"Link inside environment: {item.path}")
                if item.is_dir(follow_symlinks=False):
                    if (getattr(item.stat(follow_symlinks=False), "st_file_attributes", 0)
                            & stat.FILE_ATTRIBUTE_REPARSE_POINT
                            or item.name.lower() in (".git", ".hg", ".svn")
                            or (item.name.lower() == "conda-meta" and current != root)):
                        raise ValueError(f"Nested project or link: {item.path}")
                    stack.append(Path(item.path))


def _metadata(ws, env):
    rows = packages(env)
    if not rows or any(not p["name"] or not p["version"] for p in rows):
        raise ValueError("Incomplete package inventory: " + env["path"])
    links = [p for p in ws.options.get("profiles", []) if p["id"] == env["id"]]
    extra = dict(records.package_origins(env), links=links, files=env.get("files", []),
                 issue=env["issue"], manager=env["tool"])
    return rows, extra


def _remove(ws, env):
    path = Path(env["path"])
    if env["kind"] == "conda":
        conda = tool_path("conda", ws.options["tools"])
        if not conda:
            raise ValueError("Conda not found")
        subprocess.run([conda, "env", "remove", "--prefix", str(path), "--yes", "--json"],
                       env=dict(os.environ, CONDA_OFFLINE="true"), shell=False, check=True,
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
    else:
        shutil.rmtree(path)
    if os.path.lexists(path):
        raise OSError("Directory remains: " + str(path))


def execute(ws, paths, apply=False, output=print):
    if not paths or len(set(map(Path, paths))) != len(paths):
        raise ValueError("Specify unique environment paths.")
    targets = [_validate(ws, path) for path in paths]
    for env, _ in targets:
        output(f"{env['kind']}  {env['version']}  {len(packages(env))}  {env['path']}")
    if not apply:
        output("Preview only. --apply permanently removes every file under the listed roots.")
        return
    for env, _ in targets:
        _tree_check(Path(env["path"]))
    bundle = dict(created=int(time.time()), snapshots=[], removed=[])
    filename = "purge-" + secrets.token_hex(8) + ".json"
    archive = discovery.CACHE / filename
    # No removal until every inventory has been written and independently read back.
    for env, _ in targets:
        rows, extra = _metadata(ws, env)
        toolkit = next((p["toolkit"] for p in extra["links"] if p.get("toolkit")), "")
        entry = records.snapshot(env, env["project"], toolkit, "永久移除前", archive=extra)
        data = records.record(entry["key"])
        if (not data or data["packages"] != rows or data["archive"] != extra or
                data["environment"] != env["path"] or data["version"] != env["version"]):
            raise ValueError("Snapshot verification failed: " + env["path"])
        bundle["snapshots"].append(data)
    save(filename, bundle)
    if load(filename, None) != bundle:
        raise ValueError("Archive verification failed.")
    output(f"Verified {len(targets)} inventories: {archive}")
    for (env, ident), data in zip(targets, bundle["snapshots"]):
        ws.options.update(load("options.json", {}))
        fresh, current = _validate(ws, env["path"])
        if (current != ident or fresh["version"] != data["version"] or
                _metadata(ws, fresh) != (data["packages"], data["archive"]) or
                records.record(data["key"]) != data or load(filename, None) != bundle):
            raise ValueError("Environment or archive changed: " + env["path"])
        output("Removing " + env["path"])
        _remove(ws, fresh)
        bundle["removed"].append(env["path"])
        save(filename, bundle)
        ws.options.update(load("options.json", {}))
        ws.options["profiles"] = [p for p in ws.options.get("profiles", []) if p["id"] != env["id"]]
        ws.options["pins"] = [i for i in ws.options.get("pins", []) if i != env["id"]]
        save("options.json", ws.options)
        ws.known.discard(env["path"])
    ws.refresh()
    output(f"Removed {len(bundle['removed'])} environments. {archive}")
    return archive
