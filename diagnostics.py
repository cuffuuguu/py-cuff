"""Read-only, allow-listed diagnostics. Never execute discovered programs."""
from layout import WINDOWS, BIN, NVCC
import os
from pathlib import Path
import sys

from discovery import key

VARS = ("PYTHONHOME", "PYTHONPATH", "PYTHONUSERBASE", "PYTHONNOUSERSITE",
        "PYTHONSAFEPATH", "PYTHONUTF8", "PYTHONIOENCODING", "PYTHONSTARTUP",
        "VIRTUAL_ENV", "CONDA_PREFIX", "CONDA_DEFAULT_ENV", "CONDARC", "PIP_CONFIG_FILE",
        "PIP_TARGET", "PIP_PREFIX", "PIP_USER", "UV_CONFIG_FILE", "UV_PYTHON",
        "UV_PROJECT_ENVIRONMENT", "UV_CACHE_DIR", "CUDA_PATH", "CUDA_HOME")
COMMANDS = ("python", "pip", "py", "uv", "conda", "nvcc", "py-cuff")


def persistent():
    if os.name != "nt":
        return {}, {}
    import winreg
    def read(hive, location):
        result = {}
        try:
            with winreg.OpenKey(hive, location) as k:
                for name in (*VARS, "Path"):
                    try:
                        value, kind = winreg.QueryValueEx(k, name)
                        if kind in (winreg.REG_SZ, winreg.REG_EXPAND_SZ):
                            result[name] = value
                    except OSError:
                        continue
        except OSError:
            pass
        return result
    return (read(winreg.HKEY_CURRENT_USER, "Environment"),
            read(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"))


def locations(value):
    return [os.path.expandvars(v.strip().strip('"')) for v in value.split(os.pathsep)]


def inspect_paths(values):
    found = {n:[] for n in COMMANDS}
    warnings, seen = [], set()
    extensions = tuple(ext.lower() for ext in values.get("PATHEXT", ".COM;.EXE;.BAT;.CMD").split(";")
                       if ext.lower() in (".com",".exe",".bat",".cmd"))
    if not WINDOWS:
        extensions = ("",)
        found.update(python3=[], pip3=[])
    for i, folder in enumerate(locations(values.get("PATH", "")), 1):
        label = f"PATH #{i}"
        path = Path(folder)
        if not folder or not path.is_absolute():
            warnings.append((label, "相對路徑或空項目", folder or "∅"))
            continue
        if str(path).startswith("\\\\"):
            warnings.append((label, "未檢查網路路徑", folder))
            continue
        if key(path) in seen:
            warnings.append((label, "重複", folder))
            continue
        seen.add(key(path))
        if not os.path.isdir(path):
            warnings.append((label, "無法存取", folder))
            continue
        for name in found:
            for ext in extensions:
                command = path / (name+ext)
                if command.is_file() and (WINDOWS or os.access(command, os.X_OK)):
                    found[name].append(str(command))
    return found, warnings


def report(values=None, scopes=None):
    env = os.environ if values is None else values
    user, machine = persistent() if scopes is None else scopes
    commands, warnings = inspect_paths(env)
    def first(name):
        return Path(commands[name][0]) if commands.get(name) else None

    python, pip, nvcc = first("python") or first("python3"), first("pip") or first("pip3"), first("nvcc")
    if not python:
        warnings.append(("python", "未在 PATH 找到", ""))
    else:
        if python.parent.name.casefold() == "windowsapps":
            warnings.append(("python", "Windows 應用程式別名優先", str(python)))
        if pip and pip.parent not in (python.parent, python.parent / "Scripts"):
            warnings.append(("pip", "與 Python 路徑不一致，建議使用 python -m pip", str(pip)))
        for k, subdir in (("VIRTUAL_ENV",BIN), ("CONDA_PREFIX","" if WINDOWS else BIN)):
            if env.get(k) and python.parent != Path(env[k]) / subdir:
                warnings.append((k, "與優先 Python 不一致", str(python)))

    if env.get("CONDA_PREFIX") and env.get("VIRTUAL_ENV"):
        warnings.append(("CONDA_PREFIX + VIRTUAL_ENV", "可能有巢狀環境", ""))
    for k in ("PYTHONHOME", "PYTHONPATH", "PIP_PREFIX", "PIP_TARGET", "PIP_USER"):
        if env.get(k):
            warnings.append((k, "可能改變匯入或安裝位置", env[k]))
    variables = []
    for k in VARS:
        row = dict(name=k, process=env.get(k, ""), user=user.get(k, ""), machine=machine.get(k, ""))
        if not any([row["process"],row["user"],row["machine"]]):
            continue
        variables.append(row)
        if row["user"] and row["machine"] and row["user"] != row["machine"]:
            warnings.append((k, "使用者與系統值不同", ""))
        if not row["process"]:
            continue
        if k in {"PYTHONHOME","PYTHONPATH","PYTHONUSERBASE","PYTHONSTARTUP","VIRTUAL_ENV","CONDA_PREFIX",
                 "PIP_CONFIG_FILE","UV_CONFIG_FILE","CONDARC","CUDA_PATH","CUDA_HOME"}:
            for p in locations(row["process"]):
                if not p or not Path(p).is_absolute():
                    if p.lower() != "nul":
                        warnings.append((k,"相對路徑或空項目",p or "∅"))
                elif not p.startswith("\\\\") and not os.path.exists(p):
                    warnings.append((k,"無法存取",p))
    for k in ("CUDA_PATH", "CUDA_HOME"):
        if env.get(k):
            expected = Path(env[k]) / "bin" / NVCC
            if not nvcc or key(nvcc) != key(expected):
                warnings.append((k, "與優先 nvcc 不一致", str(expected)))
    return dict(commands=commands, variables=variables, launcher=sys.executable,
                issues=[dict(name=k, message=m, path=p) for k,m,p in warnings],
                pathScopes={"process":env.get("PATH", ""), "user":user.get("Path",""), "machine":machine.get("Path","")})


def display(data, t=str):
    print("\npy-cuff / " + t("環境變數檢查"))
    print("py-cuff Python", data["launcher"])
    for k, paths in data["commands"].items():
        print(f"  {k:8} {paths[0] if paths else '—'}")
        for path in paths[1:]:
            print("            " + path)
    print("\n" + t("目前程序 / 使用者 / 系統"))
    for row in data["variables"]:
        print(row["name"], " | ".join(row[k] or "—" for k in ("process","user","machine")))
    print("\n" + t("待檢查"), len(data["issues"]))
    for row in data["issues"]:
        print("  !", row["name"], t(row["message"]), row["path"])
