"""Local inventory. Only read marker files and distribution metadata."""
from layout import WINDOWS, BIN, DATA, CONDA, interpreter, site_dir, python_lib, user_lib
import ctypes
import hashlib
import os
import re
import sys
from pathlib import Path

from discovery import BUNDLED, key

HOME = Path.home()
LOCAL = Path(os.environ.get("LOCALAPPDATA", HOME / "AppData/Local")) if WINDOWS else DATA
ROAM = Path(os.environ.get("APPDATA", HOME / "AppData/Roaming")) if WINDOWS else DATA


def children(parent):
    try:
        return [p for p in parent.iterdir() if p.is_dir()]
    except OSError:
        return []


def registry():
    if os.name != "nt":
        return
    import winreg
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for view in (winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY):
            def subkeys(name):
                try:
                    with winreg.OpenKey(hive, name, 0, winreg.KEY_READ | view) as handle:
                        return [winreg.EnumKey(handle, i) for i in range(winreg.QueryInfoKey(handle)[0])]
                except OSError:
                    return []
            for vendor in subkeys(r"Software\Python"):
                base = "Software\\Python\\" + vendor
                for tag in subkeys(base):
                    try:
                        with winreg.OpenKey(hive, base + "\\" + tag + "\\InstallPath", 0,
                                            winreg.KEY_READ | view) as handle:
                            yield Path(winreg.QueryValue(handle, ""))
                    except OSError:
                        pass


def candidates():
    roots = [Path(sys.base_prefix), Path(sys.prefix), *registry()]
    for var in ("VIRTUAL_ENV", "CONDA_PREFIX"):
        if os.environ.get(var):
            roots.append(Path(os.environ[var]))
    for folder in os.get_exec_path():
        p = Path(folder.strip('"'))
        if not p.is_absolute() or "windowsapps" in folder.lower():
            continue
        if not WINDOWS:
            if p.name in ("bin", "condabin") and any((p / n).is_file() for n in ("python3", "python", "conda")):
                roots.append(p.parent)
            continue
        if os.path.isfile(p / "python.exe"):
            roots.append(p.parent if p.name.lower() == "scripts" else p)
        if os.path.isfile(p / "conda.exe"):
            roots.append(p.parent)
    for parent in (HOME, LOCAL, Path(os.environ.get("ProgramData", "C:/ProgramData")) if WINDOWS else Path("/opt")):
        roots.extend(parent / name for name in ("anaconda3", "miniconda3", "miniforge3", "mambaforge"))
    locations = [ROAM/"uv/python", HOME/".virtualenvs", HOME/".conda/envs", HOME/"Envs", HOME/"venvs"]
    if WINDOWS:
        locations.extend([LOCAL/"Programs/Python", HOME/"AppData/Local/Programs/Python",
                          HOME/".pyenv/pyenv-win/versions", LOCAL/"pypoetry/Cache/virtualenvs"])
    else:
        locations.extend([HOME/".pyenv/versions", HOME/".cache/pypoetry/virtualenvs",
                          DATA/"uv/tools", DATA/"py-cuff/envs", DATA/"py-cuff/python"])
    if os.environ.get("UV_PYTHON_INSTALL_DIR"):
        locations.append(Path(os.environ["UV_PYTHON_INSTALL_DIR"]))
    for folder in locations:
        if folder.is_absolute():
            roots.extend(children(folder))
    try:
        for line in (HOME / ".conda/environments.txt").read_text(encoding="utf-8-sig").splitlines():
            if line.strip():
                roots.append(Path(line.strip()))
    except (OSError, UnicodeError):
        pass
    for root in dict.fromkeys(roots):
        yield root
        if (root / "conda-meta").is_dir():
            yield from children(root / "envs")


def windows_version(exe):
    if os.name != "nt":
        return ""
    api = ctypes.windll.version
    size = api.GetFileVersionInfoSizeW(str(exe), None)
    if not size:
        return ""
    buf = ctypes.create_string_buffer(size)
    info = ctypes.POINTER(ctypes.c_uint32)()
    length = ctypes.c_uint()
    if (api.GetFileVersionInfoW(str(exe), 0, size, buf)
            and api.VerQueryValueW(buf, "\\", ctypes.byref(info), ctypes.byref(length))
            and length.value >= 24):
        a, b = info[4], info[5]
        micro = (b >> 16) // 1000
        return f"{a >> 16}.{a & 65535}.{micro}"
    return ""


def conda_records(path):
    try:
        for record in os.listdir(path / "conda-meta"):
            if record.endswith(".json"):
                fields = record[:-5].rsplit("-", 2)
                if len(fields) == 3:
                    yield fields[0], fields[1]
    except OSError:
        return


def environment_id(folder):
    return hashlib.sha256(key(folder).encode()).hexdigest()[:20]


def shared_source(folder):
    """Read only our one-line path marker. Never evaluate .pth code."""
    if not WINDOWS and not (Path(folder) / "pyvenv.cfg").is_file():
        return None
    marker = site_dir(folder) / "py-cuff-shared.pth"
    try:
        with marker.open(encoding="utf-8-sig") as f:
            lines = f.read(32768).splitlines()
    except (OSError, UnicodeError):
        return None
    if len(lines) == 1:
        site = Path(lines[0])
        if (site.is_absolute() and not str(site).startswith("\\\\") and ".." not in site.parts
                and site.name == "site-packages" and site.parent.name == "Lib" and WINDOWS):
            return site.parent.parent
        if (not WINDOWS and site.is_absolute() and ".." not in site.parts and site.name == "site-packages"
                and re.fullmatch(r"python3\.\d+t?", site.parent.name) and site.parent.parent.name == "lib"):
            return site.parents[2]
    return None


def shared_in_use(ws, path):
    return any(shared_source(e["path"]) == path for e in ws.data["envs"] if e["kind"] == "venv")


PROTECTED_SOURCE = "共用環境受保護。請在專案 .venv 安裝套件，或使用 py-cuff sandbox run。"


def protected_source(env, options, paths):
    """Protect current and previous sources even after switching the default."""
    path = Path(env["path"]).resolve()
    ident = environment_id(path)
    if ident in (options.get("shared"), options.get("aiRuntime", {}).get("id")):
        return True
    if sum(p["id"] == ident for p in options.get("profiles", [])) > 1:
        return True
    return any(shared_source(p) == path for p in paths)


def require_writable(ws, env):
    paths = (e["path"] for e in ws.data["envs"] if e["kind"] == "venv")
    if protected_source(env, ws.options, paths):
        raise ValueError(PROTECTED_SOURCE)


def describe(folder):
    p = Path(folder)
    if BUNDLED and p == Path(sys.base_prefix):
        return
    if not p.is_absolute() or not p.name or not p.is_dir():
        return
    cfg = p / "pyvenv.cfg"
    py = interpreter(p)
    version, base, missing = "", False, ""
    if cfg.is_file():
        kind = "venv"
        if WINDOWS and not (p/"Scripts").is_dir() and (p/"bin").is_dir():
            return
        fields = {}
        for line in cfg.read_text(encoding="utf-8-sig", errors="replace").splitlines():
            k, _, v = line.partition("=")
            fields[k.strip().lower()] = v.strip()
        version = fields.get("version") or fields.get("version_info", "")
        version = re.split(r"[^0-9.]", version)[0].rstrip(".")
        home = fields.get("home")
        if not WINDOWS and not (p/"bin").is_dir():
            return
        if home and Path(home).is_absolute() and not any((Path(home)/name).is_file()
                for name in (("python.exe",) if WINDOWS else ("python", "python3", "python"+".".join(version.split(".")[:2])))):
            missing = "原始 Python 路徑已失效"
    elif (p / "conda-meta/history").is_file():
        kind = "conda"
        version = next((v for n, v in conda_records(p) if n == "python"), "")
        base = (p / BIN / CONDA).is_file() or (p / "condabin" / ("conda.bat" if WINDOWS else CONDA)).is_file()
    elif not WINDOWS and py.is_file() and not (p / "conda-meta").exists():
        if p == Path(sys.base_prefix):
            version = ".".join(map(str, sys.version_info[:3]))
        else:
            tag = re.match(r"cpython-(3\.\d+\.\d+)-linux-", p.name)
            exe_tag = re.fullmatch(r"python(3\.\d+)t?", py.resolve().name)
            version = tag[1] if tag else exe_tag[1] if exe_tag else ""
        if not (python_lib(p, version) / "os.py").is_file():
            return
        kind = "system"
    elif WINDOWS and py.is_file() and (p / "Lib/os.py").is_file() and not (p / "conda-meta").exists():
        kind = "system"
        version = windows_version(py)
    else:
        return
    if not py.is_file() or (not WINDOWS and not os.access(py, os.X_OK)):
        missing = "找不到 python.exe" if WINDOWS else "找不到 Python"
    name = "base" if base else p.name
    if kind == "venv" and name.lower() in (".venv", "venv", ".env", "env"):
        name = p.parent.name or name
    return dict(id=environment_id(p), name=name,
                path=str(p), exe=str(py), kind=kind, version=version, base=base,
                issue=missing, current=key(p) == key(sys.prefix))


def norm(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def packages(env):
    root = Path(env["path"])
    records = {}
    if env["kind"] == "conda":
        for name, version in conda_records(root):
            records[norm(name)] = dict(name=name, version=version, source="conda")
    folders = [(site_dir(root, env.get("version", "")), "pip")]
    if env["kind"] == "system" and env["version"]:
        if not WINDOWS:
            folders.extend([(root/"lib/python3/dist-packages","pip"), (python_lib(root, env["version"])/"dist-packages","pip")])
        folders.append((user_lib(env["version"])/"site-packages", "user"))
    for folder, source in folders:
        try:
            files = os.listdir(folder)
        except OSError:
            continue
        for info in files:
            if not info.lower().endswith((".dist-info", ".egg-info")) or info.startswith(("~", "-")):
                continue
            if (folder / info / "py-cuff.shared").is_file():
                continue  # A local registration, not a second copy of the package.
            name, _, version = info.rsplit(".", 1)[0].partition("-")
            if info.endswith(".egg-info"):
                try:
                    meta = folder / info
                    with (meta / "PKG-INFO" if meta.is_dir() else meta).open(encoding="utf-8", errors="replace") as f:
                        for line in f:
                            if line.startswith("Name: "):
                                name = line[6:].strip()
                            if line.startswith("Version: "):
                                version = line[9:].strip()
                                break
                except OSError:
                    pass
            name = name.replace("_", "-")
            k = norm(name)
            if k in records and records[k]["source"] == "conda":
                continue
            records[k] = dict(name=name, version=version, source=source)
    return sorted(records.values(), key=lambda x: x["name"].casefold())
