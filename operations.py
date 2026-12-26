"""Build explicit argv for one verified environment at a time."""
from layout import WINDOWS
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from inventory import HOME, ROAM, LOCAL, describe, norm, packages
from discovery import BUNDLED, ROOT

NAME = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?")
VERSION = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._+!-]*")
PROTECTED = {"python", "pip", "conda", "conda-package-handling", "conda-libmamba-solver"}
LABELS = dict(install="安裝套件", upgrade="更新套件", remove="移除套件", check="檢查相依性",
              bootstrap="安裝 pip", create="建立環境", export="匯出環境", sync="同步 uv 專案",
              add="加入專案依賴", drop="移除專案依賴")


def tool_path(name, tools):
    if tools.get(name):
        return tools[name] if Path(tools[name]).is_file() else ""
    if not WINDOWS:
        if name == "uv":
            candidates = (shutil.which("uv"), HOME/".local/bin/uv", HOME/".cargo/bin/uv")
        else:
            candidates = (os.environ.get("CONDA_EXE"), shutil.which("conda"),
                          *(HOME / n / "bin/conda" for n in ("miniconda3","anaconda3","miniforge3","mambaforge")))
        return next((str(p) for p in candidates if p and Path(p).is_absolute()
                     and Path(p).is_file() and os.access(p, os.X_OK)), "")
    if name == "uv":
        if BUNDLED:
            return str(ROOT.parent / "runtime/uv.exe")
        for path in (shutil.which("uv.exe"), HOME / ".local/bin/uv.exe", HOME / ".cargo/bin/uv.exe",
                     LOCAL / "Microsoft/WinGet/Links/uv.exe", *sorted((ROAM / "Python").glob("Python*/Scripts/uv.exe"), reverse=True)):
            if path and Path(path).is_file():
                return str(path)
        return ""
    for path in (os.environ.get("CONDA_EXE"), Path(sys.base_prefix) / "Scripts/conda.exe",
                 shutil.which("conda.exe"), HOME / "miniconda3/Scripts/conda.exe",
                 HOME / "anaconda3/Scripts/conda.exe", HOME / "miniforge3/Scripts/conda.exe"):
        if path and Path(path).is_absolute() and Path(path).suffix.lower() == ".exe" and Path(path).is_file():
            return str(path)
    return ""


def build(env, data, tools=None):
    def cli(name):
        path = tool_path(name, tools or {})
        if not path:
            raise ValueError(f"找不到 {name}，請在「路徑管理」指定位置。")
        return path

    action = data["action"]
    root = env["path"]
    py = [env["exe"], "-I", "-X", "utf8"]
    if action == "create":
        target = Path(data["target"].strip())
        if (not target.is_absolute() or target.exists() or not target.parent.is_dir()
                or not target.name or ".." in target.parts
                or (WINDOWS and (target.is_reserved() or target.name.endswith((".", " "))
                                 or any(c in str(target)[2:] for c in '<>:"|?*')))):
            raise ValueError("請輸入尚不存在的完整資料夾路徑，上層目錄須已存在。")
        if data["kind"] == "conda":
            version = data["version"].strip()
            if not re.fullmatch(r"3\.\d{1,2}(?:\.\d{1,2})?", version):
                raise ValueError("Python 版本格式應為 3.12 或 3.12.1。")
            return [cli("conda"), "create", "--yes", "--prefix", str(target), "python=" + version, "pip"]
        if data["kind"] == "uv" and not env["issue"]:
            return [cli("uv"), "venv", "--python", env["exe"], str(target)]
        if data["kind"] != "venv" or env["issue"]:
            raise ValueError("請選擇可用的 Python。")
        return py + ["-m", "venv", str(target)]
    fresh = describe(root)
    if not fresh or fresh["kind"] != env["kind"] or fresh["issue"]:
        raise ValueError("環境已失效，請重新掃描。")
    if action in {"sync", "add", "drop"} and env["uvProject"]:
        cmd = [cli("uv"), {"sync":"sync", "add":"add", "drop":"remove"}[action], "--project", env["project"]]
        if action == "sync":
            return cmd + ["--locked"]
        if not NAME.fullmatch(data["name"]):
            raise ValueError("請輸入有效的套件名稱。")
        return cmd + [data["name"]]
    if not WINDOWS and env["kind"] == "system" and action not in ("check", "export"):
        raise ValueError("系統 Python 僅供檢視，請使用專案虛擬環境。")
    if action == "bootstrap":
        if env["kind"] == "conda":
            return [cli("conda"), "install", "--yes", "--prefix", root, "pip"]
        return py + ["-m", "ensurepip", "--upgrade"]
    # Include per-user packages only for the standalone interpreter.
    if env["kind"] == "system":
        py.remove("-I")
    pip = py + ["-m", "pip", "--disable-pip-version-check", "--no-input"]
    uv = env["tool"] == "uv" and tool_path("uv", tools or {})
    if uv:
        verb = {"check":"check", "export":"freeze", "remove":"uninstall"}.get(action, "install")
        uv_args = [uv, "pip", verb, "--python", env["exe"]]
    if action == "check":
        return uv_args if uv else pip + ["check"]
    if action == "export":
        if env["kind"] == "conda":
            return [cli("conda"), "env", "export", "--prefix", root]
        return uv_args if uv else pip + ["freeze"]
    if action not in ("install", "upgrade", "remove"):
        raise ValueError("不支援的操作。")
    name = data["name"].strip()
    version = data.get("version", "").strip()
    if not NAME.fullmatch(name) or (version and not VERSION.fullmatch(version)):
        raise ValueError("請輸入一個有效的套件名稱與版本。")
    source = data["source"]
    installed = next((p for p in packages(env) if norm(p["name"]) == norm(name)), None)
    if action != "install" and not installed:
        raise ValueError("找不到這個套件，請更新清單。")
    if installed and source != installed["source"]:
        raise ValueError("請使用原本的套件管理器操作。")
    if norm(name) in PROTECTED and (action == "remove" or norm(name) in {"python", "conda"}):
        raise ValueError("核心元件受保護。")
    if source == "conda" and env["kind"] == "conda":
        verb = {"install": "install", "upgrade": "update", "remove": "remove"}[action]
        return [cli("conda"), verb, "--prefix", root, "--yes", name + ("=" + version if version else "")]
    if source not in ("pip", "user") or (source == "user" and env["kind"] != "system"):
        raise ValueError("套件來源不適用於這個環境。")
    if uv:
        return uv_args + (["--upgrade"] if action == "upgrade" else []) + [name + ("==" + version if version else "")]
    if action == "remove":
        return pip + ["uninstall", "-y", name]
    return (pip + ["install"] + (["--user"] if source == "user" else []) +
            (["--upgrade"] if action == "upgrade" else []) + [name + ("==" + version if version else "")])


def package_env(variables):
    """Do not inherit an installation destination from another shell or project."""
    variables = dict(variables)
    for k in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV", "PIP_TARGET", "PIP_PREFIX",
              "PIP_USER", "PIP_ROOT", "PIP_PYTHON", "PIP_REQUIREMENT", "PIP_CONSTRAINT",
              "UV_PROJECT", "UV_TARGET", "UV_PREFIX", "UV_PROJECT_ENVIRONMENT", "UV_PYTHON",
              "UV_DIRECTORY", "UV_SYSTEM_PYTHON", "UV_ACTIVE", "PYTHONUSERBASE"):
        variables.pop(k, None)
    return variables


def run(env, argv, on_output, export=False):
    variables = package_env(os.environ)
    variables.update(PYTHONUTF8="1", PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    if "--project" in argv:
        variables["UV_PROJECT_ENVIRONMENT"] = env["path"]
    base = Path(argv[0]).parent
    if not WINDOWS:
        variables["PATH"] = os.pathsep.join([str(base), variables.get("PATH", "")])
    elif base.name.lower() == "scripts":
        base = base.parent
    if WINDOWS:
        variables["PATH"] = os.pathsep.join([str(base), str(base / "Library/bin"),
                                            str(base / "Scripts"), variables.get("PATH", "")])
    with subprocess.Popen(argv, shell=False, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE if export else subprocess.STDOUT,
                          env=variables, cwd=str(Path(sys.executable).parent),
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                          text=True, encoding="utf-8", errors="replace") as proc:
        if export:
            output, errors = proc.communicate()
            if errors:
                on_output(errors)
        else:
            for line in proc.stdout:
                on_output(line)
            proc.wait()
            output = ""
        if proc.returncode:
            raise ValueError(f"指令結束代碼 {proc.returncode}，請查看輸出。")
        return output
