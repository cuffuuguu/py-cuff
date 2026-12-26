"""Retire a project venv only after the project has a working replacement."""
from layout import WINDOWS, site_dir, standard_link
import hashlib
import json
import os
from pathlib import Path
import stat
import sys

import compatibility
from inventory import describe, norm, packages, shared_in_use, shared_source
from records import snapshot, record
from research import transition, runtime


def _inventory(env):
    """Missing or unreadable package metadata must never mean 'zero dependencies'."""
    site = site_dir(env["path"])
    if site.resolve() != site:
        raise ValueError("不支援連結目錄。")
    for p in site.iterdir():
        name = p.name.lower()
        if name.endswith(".egg-link") or (name.endswith(".dist-info") and (p / "direct_url.json").exists()):
            raise ValueError("含外部或可編輯套件，請保留原環境。")
    rows = packages(env)
    if not rows or any(not p["version"] for p in rows):
        raise ValueError("無法確認完整的套件清單。")
    return rows


def _plan(ws, env):
    from changes import has_checkpoint
    path, project = Path(env["path"]), Path(env["project"])
    if has_checkpoint(path):
        raise ValueError("已有檢查點，請先 commit 或 rollback。")
    if (env["kind"] != "venv" or env["current"] or env["id"] == ws.options.get("shared")
            or path.name.lower() not in (".venv", "venv") or project != path.parent
            or path == Path.cwd() or path in Path.cwd().parents or path in Path(sys.executable).parents):
        raise ValueError("只支援已轉移的專案 .venv 或 venv。")
    profiles = ws.options.get("profiles", [])
    if shared_in_use(ws, path) or shared_source(path):
        raise ValueError("此環境正在共用套件，請保留。")
    if any(p["id"] == env["id"] for p in profiles):
        raise ValueError("仍有專案連結到這個環境。")
    links = [p for p in profiles if Path(p["path"]) == project]
    if len(links) != 1:
        raise ValueError("請先把這個專案連到另一個環境。")
    link = links[0]
    target = next((e for e in ws.data["envs"] if e["id"] == link["id"]), None)
    if not target:
        raise ValueError("替代環境失效，請重新整理。")
    dest = Path(target["path"])
    if (path.resolve() != path or dest.resolve() != dest or path == dest
            or path in dest.parents or dest in path.parents
            or getattr(path.stat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise ValueError("不支援連結目錄。")
    if any(os.environ.get(k) and Path(os.environ[k]).resolve() == path for k in ("VIRTUAL_ENV", "CONDA_PREFIX")):
        raise ValueError("啟動時此環境仍在使用。")
    source, replacement = describe(path), describe(dest)
    for fresh, expected in ((source, env), (replacement, target)):
        if (not fresh or fresh["kind"] != "venv" or fresh["id"] != expected["id"]
                or fresh["issue"] or fresh["version"] != expected["version"] or not fresh["version"]):
            raise ValueError("環境已變更或失效，請重新掃描。")
    allowed = {"scripts", "lib", "include", "etc", "share", "pyvenv.cfg", ".gitignore",
               ".lock", "cachedir.tag", "cmake", "libs"}
    if not WINDOWS:
        allowed.update(("bin", "lib64", "pyvenv.cfg", ".gitignore"))
    for child in path.iterdir():
        if standard_link(path, child):
            continue
        if (child.name.lower() not in allowed or child.is_symlink()
                or getattr(child.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise ValueError("環境根目錄另有檔案，請手動檢查。")
    old, new = _inventory(source), _inventory(replacement)
    if transition(runtime(source, old), runtime(replacement, new)):
        raise ValueError("Python 或 PyTorch 後端不同，保留舊環境。")
    compatibility.check(project, replacement)
    have = {norm(p["name"]):p["version"] for p in new}
    needed = {norm(p["name"]):p["version"] for p in old
              if norm(p["name"]) not in {"pip", "wheel", "setuptools"}}
    missing = needed.keys() - have.keys()
    if missing:
        raise ValueError("共用環境缺少：" + "、".join(sorted(missing)[:10]))
    if link["id"] != ws.options.get("shared") and any(have[k] != v for k,v in needed.items()):
        raise ValueError("替代環境的套件版本不同，保留舊環境。")
    # Bind the confirmation to both directory identities, the active link and inventories.
    identities = [(p.stat().st_dev, p.stat().st_ino) for p in (path, dest)]
    value = json.dumps([env["id"], link, identities, old, new], sort_keys=True)
    return dict(id=env["id"], target=str(dest), count=len(old),
                token=hashlib.sha256(value.encode()).hexdigest())


def validate(ws, env):
    _plan(ws, env)
    return Path(env["path"])


def preview(ws):
    rows = []
    for e in ws.data["envs"]:
        if e["kind"] != "venv" or e["id"] == ws.options.get("shared"):
            continue
        try:
            rows.append(dict(**_plan(ws,e), reason=""))
        except (ImportError, ValueError, OSError, RuntimeError) as exc:
            rows.append(dict(id=e["id"], reason=str(exc)))
    return rows


def retire(ws, env, data):
    plan = _plan(ws, env)
    if data.get("confirmation") != env["path"] or data.get("tested") is not True:
        raise ValueError("請先完成專案測試，再輸入完整環境路徑。")
    if data.get("token") != plan["token"]:
        raise ValueError("清理條件已變更，請重新預演。")
    try:
        from send2trash import send2trash
    except ImportError:
        raise ValueError("目前的 Python 缺少 Send2Trash，已中止清理。")
    saved = snapshot(env, env["project"], "", "移至資源回收筒前", replacement=plan["target"])
    verified = record(saved["key"])
    if (not verified or verified.get("id") != env["id"] or verified.get("packages") != packages(env)
            or _plan(ws, env)["token"] != plan["token"]):
        raise ValueError("快照驗證失敗，已取消清理。")
    send2trash(env["path"])
    if os.path.lexists(env["path"]):
        raise OSError("原環境仍在原處：" + env["path"])
    ws.refresh()
