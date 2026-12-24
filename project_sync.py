"""Reconcile a project-local uv environment with its shared import path."""
import csv
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory

from compatibility import deps
from discovery import ROOT, key, save
from inventory import describe, norm, packages, require_writable, shared_source
from operations import tool_path
from project_context import _bootstrap, locate, resolve, shared_venv
from workspace import Workspace


MARKER = "py-cuff.shared"
OWNED = ("METADATA", "WHEEL", "INSTALLER", "REQUESTED", MARKER, "RECORD")


def _plain(path):
    return not (path.is_symlink() or getattr(path.lstat(), "st_file_attributes", 0)
                & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _validate_registration(info):
    message = "請檢查專案套件登錄檔：" + " " + str(info)
    if (not _plain(info) or any(f.name not in OWNED or not _plain(f) or not f.is_file()
                               for f in info.iterdir())
            or (info / MARKER).read_bytes() != b"py-cuff v1\n"):
        raise ValueError(message)
    record = info / "RECORD"
    if record.is_file():
        allowed = {info.name + "/" + name for name in OWNED}
        with record.open(encoding="utf-8", newline="") as stream:
            if any(not row or row[0] not in allowed for row in csv.reader(stream)):
                raise ValueError(message)


def register_packages(parent, target):
    """uv scans local dist-info, whereas Python also follows .pth.

    Each registration owns only its own metadata. Never copy a source RECORD,
    link a package directory or give uninstallers paths into the shared venv.
    """
    source, local = (p / "Lib/site-packages" for p in (parent, target))
    if (not source.is_dir() or not local.is_dir() or local.resolve() != local
            or source.resolve() != source or source == local):
        raise ValueError("共用套件來源已失效。")
    wanted = {}
    for info in source.glob("*.dist-info"):
        if not _plain(info) or not (info / "METADATA").is_file() or (info / MARKER).exists():
            continue
        url = info / "direct_url.json"
        if url.is_file():
            origin = json.loads(url.read_text("utf-8"))
            if "dir_info" in origin or "vcs_info" in origin:
                continue
        wanted[info.name] = info
    # A previous sync can replace a registration with a real local wheel.
    # Such wheels always take precedence, including differently pinned versions.
    for info in local.glob("*.dist-info"):
        if not (info / MARKER).is_file():
            continue
        _validate_registration(info)
        origin = wanted.get(info.name)
        if (origin and (info / "METADATA").is_file() and (info / "RECORD").is_file()
                and (info / "METADATA").read_bytes() == (origin / "METADATA").read_bytes()):
            continue
        for name in OWNED:
            (info / name).unlink(missing_ok=True)
        info.rmdir()
    installed = {norm(row["name"]) for row in packages(dict(path=str(target), kind="venv"))}
    for name, info in wanted.items():
        dest = local / name
        if os.path.lexists(dest) or norm(name.split("-", 1)[0]) in installed:
            continue
        with TemporaryDirectory(dir=local, prefix=".py-cuff-") as temp:
            staged = Path(temp) / name
            staged.mkdir()
            for filename in ("METADATA", "WHEEL"):
                if (info / filename).is_file():
                    (staged / filename).write_bytes((info / filename).read_bytes())
            (staged / MARKER).write_bytes(b"py-cuff v1\n")
            (staged / "INSTALLER").write_bytes(b"py-cuff\n")
            (staged / "RECORD").write_bytes("".join(
                f"{name}/{f},,\n" for f in OWNED if f == "RECORD" or (staged / f).exists()
            ).encode("utf-8"))
            staged.rename(dest)


def _variables(target):
    variables = dict(os.environ)
    for k in list(variables):
        if k.upper() in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV", "UV_ACTIVE", "UV_PROJECT",
                         "UV_DIRECTORY", "UV_PYTHON", "UV_TARGET", "UV_PREFIX", "UV_SYSTEM_PYTHON",
                         "UV_REINSTALL", "UV_UPGRADE", "UV_PROJECT_ENVIRONMENT", "UV_PYTHON_DOWNLOADS"):
            del variables[k]
    variables["UV_PROJECT_ENVIRONMENT"] = str(target)
    return variables


def _install(uv, root, child, requirements):
    target = Path(child["path"])
    if (root / "uv.lock").is_file():
        # Keep the lock authoritative, including development groups and local
        # version suffixes. Never silently rewrite a stale lock or build user code.
        cmd = [uv, "sync", "--project", str(root), "--locked", "--no-install-project",
               "--inexact", "--no-build", "--no-python-downloads", "--python", child["exe"]]
    elif requirements:
        cmd = [uv, "pip", "install", "--no-build", "--no-python-downloads",
               "--python", child["exe"]]
        if (root / "constraints.txt").is_file():
            cmd += ["--constraint", str(root / "constraints.txt")]
        cmd += [str(req) for req in requirements]
    else:
        return
    subprocess.run(cmd, cwd=root, env=_variables(target), stdout=sys.stderr, check=True)


def _existing(root):
    env, toolkit = resolve(root)
    return dict(python=env["exe"], id=env["id"], toolkit=toolkit, mode="existing")


def prepare(folder, *, setup_only=False, checkpoint=False):
    """The no-argument CLI opts in new projects, never adopts unrelated venvs."""
    from changes import ensure_checkpoint
    ws = Workspace()
    profiles = ws.options.get("profiles", [])
    root = locate(folder, profiles)
    target = root / ".venv"
    link = next((p for p in profiles if key(p["path"]) == key(root)), None)
    parent = shared_source(target)
    existing = os.path.lexists(target)
    if ((link and (not parent or link["id"] != (describe(target) or {}).get("id")))
            or any((root / n / "pyvenv.cfg").is_file() for n in ("env", ".env", "venv"))
            or (existing and not parent)):
        result = _existing(root)
        if checkpoint:
            exe = Path(result["python"])
            selected = exe.parent.parent if exe.parent.name.lower() == "scripts" else exe.parent
            result["checkpoint"] = ensure_checkpoint(root, selected, allow_skip=True)
        return result
    if root in (root.parent, Path.home(), ROOT) or (root / "pyvenv.cfg").exists():
        raise ValueError("請指定已存在的專案資料夾。")
    uv = tool_path("uv", ws.options.get("tools", {}))
    if not uv:
        raise ValueError("找不到 uv.exe，請在「路徑管理」指定位置。")
    if parent:
        # Do not follow a project-supplied .pth to an unregistered source.
        source = next((e for e in ws.data["envs"] if Path(e["path"]) == parent), None)
        if target.resolve() != target or parent == target or not source:
            raise ValueError("共用套件來源已失效。")
    elif ws.options.get("shared"):
        source = ws.environment(ws.options["shared"])
    else:
        source = _bootstrap(ws, root, allow_project=True)
        save("options.json", ws.options)
    if source["kind"] != "venv" or source["issue"] or not source["version"]:
        raise ValueError("請先選擇有效的共用 venv。")
    parent = Path(source["path"])
    requirements, issues = deps(root, source["version"], include_constraints=False)
    # Parse constraints with the same strict grammar before passing the file to uv.
    if (root / "constraints.txt").is_file():
        _, issues = deps(root, source["version"])
    if issues and not setup_only:
        raise ValueError("此專案需保留獨立環境：" + "、".join(issues[:8]))
    if (root / "uv.lock").exists() and not (root / "pyproject.toml").is_file():
        raise ValueError("找不到 pyproject.toml")
    if not existing:
        shared_venv(ws, root, automatic=True)
    child = describe(target)
    if (not child or child["issue"] or child["kind"] != "venv"
            or child["version"].split(".")[:2] != source["version"].split(".")[:2]):
        raise ValueError("環境已失效，請重新掃描。")
    require_writable(ws, child)
    # Existing registrations may change during refresh. New projects need
    # their working shared layer in the backup, before any project installs.
    result = dict(python=child["exe"], id=child["id"], toolkit=(link or {}).get("toolkit", ""),
                  shared=str(parent), mode="shared")
    if checkpoint and existing:
        result["checkpoint"] = ensure_checkpoint(root, target)
    register_packages(parent, target)
    if checkpoint and not existing:
        result["checkpoint"] = ensure_checkpoint(root, target)
    if not setup_only:
        _install(uv, root, child, requirements)
    return dict(result, local=packages(child))
