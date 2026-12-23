"""Only retire an entire migrated project venv, never delete individual library files."""
import os
from pathlib import Path
import stat

import compatibility
from inventory import describe, norm, packages
from records import snapshot
from research import transition, runtime


def validate(ws, env):
    shared = next((e for e in ws.data["envs"] if e["id"] == ws.options.get("shared")), None)
    if not shared:
        raise ValueError("請先建立共用超集合。")
    path = Path(env["path"])
    project = Path(env["project"])
    if (env["kind"] != "venv" or env["current"] or env["id"] == shared["id"] or
            path.name.lower() not in (".venv", "venv") or project != path.parent or
            not (path / "pyvenv.cfg").is_file() or path == Path.cwd() or path in Path.cwd().parents):
        raise ValueError("只支援已轉移的專案 .venv 或 venv。")
    if not describe(shared["path"]) or not Path(shared["exe"]).is_file():
        raise ValueError("共用環境失效。")
    if path.resolve() != path or path in Path(shared["path"]).resolve().parents:
        raise ValueError("不支援連結目錄。")
    if transition(runtime(env), runtime(shared)):
        raise ValueError("Python 或 PyTorch 後端不同，保留舊環境。")
    profiles = ws.options.get("profiles", [])
    if any(p["id"] == env["id"] for p in profiles):
        raise ValueError("仍有專案連結到這個環境。")
    if not any(p["id"] == shared["id"] and Path(p["path"]) == project for p in profiles):
        raise ValueError("原專案尚未切換到共用環境。")
    if os.environ.get("VIRTUAL_ENV") and Path(os.environ["VIRTUAL_ENV"]) == path:
        raise ValueError("啟動時此環境仍在使用。")
    allowed = {"scripts", "lib", "include", "etc", "share", "pyvenv.cfg", ".gitignore",
               ".lock", "cachedir.tag", "cmake", "libs"}
    if any(p.name.lower() not in allowed for p in path.iterdir()):
        raise ValueError("環境根目錄另有檔案，請手動檢查。")
    if getattr(path.stat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError("不支援連結目錄。")
    if any((path / "Lib/site-packages").glob("*.dist-info/direct_url.json")):
        raise ValueError("含外部或可編輯套件，請保留原環境。")
    compatibility.check(project, shared)
    have = {norm(p["name"]) for p in packages(shared)}
    missing = {norm(p["name"]) for p in packages(env)} - have - {"pip", "wheel", "setuptools"}
    if missing:
        raise ValueError("共用環境缺少：" + "、".join(sorted(missing)[:10]))
    return path


def preview(ws):
    rows = []
    for e in ws.data["envs"]:
        if e["kind"] != "venv" or e["id"] == ws.options.get("shared"):
            continue
        reason = ""
        try:
            validate(ws, e)
        except (ValueError, OSError, RuntimeError) as exc:
            reason = str(exc)
        rows.append(dict(id=e["id"], reason=reason))
    return rows


def retire(ws, env, data):
    path = validate(ws, env)
    if data.get("confirmation") != str(path) or data.get("tested") is not True:
        raise ValueError("請先完成專案測試，再輸入完整環境路徑。")
    try:
        from send2trash import send2trash
    except ImportError:
        raise ValueError("目前的 Python 缺少 Send2Trash，已中止清理。")
    snapshot(env, env["project"], "", "移至資源回收筒前")
    send2trash(str(path))
    ws.refresh()
