"""Read-only Windows environment discovery. Never launch a discovered interpreter."""
import ctypes
import json
import os
from pathlib import Path
import stat
import sys

ROOT = Path(__file__).resolve().parent
BUNDLED = ROOT.name == "app" and Path(sys.executable).parent == ROOT.parent / "runtime/python"
if BUNDLED:
    CACHE = Path(os.environ["LOCALAPPDATA"]) / "py-cuff/state"
else:
    CACHE = ROOT / ".pydeck" if (ROOT / ".pydeck/options.json").is_file() else ROOT / ".py-cuff"
CONFIGS = {"pyproject.toml", "uv.toml", "uv.lock", ".python-version", "pipfile", "pipfile.lock",
           "poetry.lock", "pdm.lock", "environment.yml", "environment.yaml", "conda-lock.yml",
           ".condarc", "condarc", "pip.ini", "pip.conf", "pyvenv.cfg", "setup.cfg", "tox.ini",
           "setup.py", "pdm.toml", "poetry.toml", "pyrightconfig.json", "runtime.txt"}


def config_file(name):
    name = name.lower()
    return name in CONFIGS or (name.startswith(("requirements", "constraints")) and name.endswith((".txt", ".in")))


def drives():
    if os.name != "nt":
        return []
    return [d for d in (f"{chr(c)}:\\" for c in range(65, 91))
            if ctypes.windll.kernel32.GetDriveTypeW(d) == 3 and os.path.isdir(d)]


def key(path):
    return os.path.normcase(os.path.abspath(path))


def save(name, data):
    CACHE.mkdir(exist_ok=True, parents=True)
    target = CACHE / name
    temp = target.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    temp.replace(target)


def scan(roots, found, stopped=lambda: False, progress=lambda *a: None):
    stack = list(reversed(roots))
    count = errors = 0
    while stack and not stopped():
        path = stack.pop()
        if BUNDLED and Path(path) == ROOT.parent / "runtime":
            continue
        count += 1
        if count % 250 == 1:
            progress(path, count, errors)
        children = []
        names = set()
        try:
            with os.scandir(path) as entries:
                for item in entries:
                    name = item.name.lower()
                    if config_file(name) or name in {"python.exe", "conda-meta", "lib"}:
                        names.add(name)
                    if name in {"$recycle.bin", "system volume information", ".git", ".hg", ".svn",
                                "node_modules", "site-packages", "__pycache__", ".pytest_cache", ".pydeck", ".py-cuff",
                                ".mypy_cache", ".ruff_cache", ".pnpm-store", "winsxs", "windowsapps",
                                "cache_data", "code cache", "gpucache", ".gradle", "objects", "vendor"}:
                        continue
                    if item.is_dir(follow_symlinks=False):
                        if os.name == "nt" and item.stat(follow_symlinks=False).st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                            continue
                        children.append(item.path)
        except OSError:
            errors += 1
            continue
        if any(map(config_file, names)) or "conda-meta" in names or {"python.exe", "lib"} <= names:
            found(path)
        # A Conda package cache contains unpacked copies, not environments.
        for child in reversed(children):
            name = os.path.basename(child).lower()
            if name == "pkgs" and "conda-meta" in names:
                continue
            if name in {"lib", "scripts", "include", "library", "conda-meta"} and ("pyvenv.cfg" in names or "conda-meta" in names):
                continue
            stack.append(child)
    return dict(folders=count, errors=errors, cancelled=stopped())


def load(name, fallback):
    try:
        return json.loads((CACHE / name).read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return fallback
