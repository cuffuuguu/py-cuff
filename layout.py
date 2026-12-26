"""Interpreter paths on Windows and Linux. Never execute a discovered interpreter."""
import os
from pathlib import Path
import re
import sys

WINDOWS = os.name == "nt"
BIN = "Scripts" if WINDOWS else "bin"
PYTHON = "python.exe" if WINDOWS else "python"
VENV_PY = Path(BIN) / PYTHON
NVCC = "nvcc.exe" if WINDOWS else "nvcc"
UV = "uv.exe" if WINDOWS else "uv"
CONDA = "conda.exe" if WINDOWS else "conda"


def _xdg(name, fallback):
    path = Path(os.environ.get(name, ""))
    return path if path.is_absolute() else Path.home() / fallback


DATA = _xdg("XDG_DATA_HOME", ".local/share")
STATE = _xdg("XDG_STATE_HOME", ".local/state")


def prefix(exe):
    # Resolving bin/python itself would point to the base interpreter on Linux.
    exe = Path(exe)
    return exe.parent.parent if exe.parent.name.lower() == BIN.lower() else exe.parent


def interpreter(root):
    root = Path(root)
    if WINDOWS:
        return root / ("Scripts/python.exe" if (root/"pyvenv.cfg").is_file() else "python.exe")
    if not (root/"pyvenv.cfg").is_file() and (root/"bin/python3").is_file():
        return root/"bin/python3"
    py = root / "bin/python"
    return py if py.is_file() else root / "bin/python3"


def python_lib(root, version=""):
    root = Path(root)
    if WINDOWS:
        return root / "Lib"
    if not version:
        try:
            cfg = (root/"pyvenv.cfg").read_text("utf-8", errors="replace")
            match = re.search(r"(?m)^version(?:_info)?\s*=\s*([\d.]+)", cfg)
            version = match[1] if match else ""
        except OSError:
            version = ""
    minor = ".".join(version.split(".")[:2])
    if re.fullmatch(r"3\.\d+", minor):
        directory = root / "lib" / ("python" + minor)
        if directory.is_dir():
            return directory
        if directory.with_name(directory.name+"t").is_dir():
            return directory.with_name(directory.name+"t")
    try:
        libs = [p for p in (root/"lib").glob("python3.*")
                if re.fullmatch(r"python3\.\d+t?", p.name) and p.is_dir()]
        if len(libs) == 1:
            return libs[0]
    except OSError:
        pass
    return root / "lib" / f"python{sys.version_info.major}.{sys.version_info.minor}"


def site_dir(root, version=""):
    return python_lib(root, version) / "site-packages"


def user_lib(version):
    minor = ".".join(version.split(".")[:2])
    if WINDOWS:
        return Path(os.environ.get("APPDATA", Path.home()/"AppData/Roaming"))/"Python"/("Python"+minor.replace(".", ""))
    return Path(os.environ.get("PYTHONUSERBASE") or Path.home()/".local")/"lib"/("python"+minor)


def standard_link(root, path):
    """Allow only the usual venv executable and lib64 links, never traverse them."""
    if WINDOWS or not path.is_symlink():
        return False
    if path == root / "lib64":
        return os.readlink(path) == "lib" and not (root/"lib").is_symlink()
    if path.parent != root / "bin" or not re.fullmatch(r"python(?:3(?:\.\d+t?)?)?", path.name):
        return False
    try:
        actual = path.resolve(strict=True)
        if not actual.is_file() or not re.fullmatch(r"python(?:3(?:\.\d+t?)?)?", actual.name):
            return False
        home = next(line.partition("=")[2].strip() for line in
                    (root/"pyvenv.cfg").read_text("utf-8").splitlines() if line.partition("=")[0].strip()=="home")
        return (actual.parent == root/"bin" or
                (Path(home).is_absolute() and actual.parent == Path(home).resolve()))
    except (OSError, RuntimeError, StopIteration, UnicodeError):
        return False
