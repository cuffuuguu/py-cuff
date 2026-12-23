"""Read-only Windows environment discovery. Never launch a discovered interpreter."""
import ctypes
import json
import os
from pathlib import Path
import stat
import sys

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / ".pydeck"


def drives():
    if os.name != "nt":
        return []
    return [d for d in (f"{chr(c)}:\\" for c in range(65, 91))
            if ctypes.windll.kernel32.GetDriveTypeW(d) == 3 and os.path.isdir(d)]


def key(path):
    return os.path.normcase(os.path.abspath(path))


def save(name, data):
    CACHE.mkdir(exist_ok=True)
    target = CACHE / name
    temp = target.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    temp.replace(target)


def scan(roots, found, stopped=lambda: False, progress=lambda *a: None):
    stack = list(reversed(roots))
    count = errors = 0
    while stack and not stopped():
        path = stack.pop()
        count += 1
        if count % 250 == 1:
            progress(path, count, errors)
        children = []
        names = set()
        try:
            with os.scandir(path) as entries:
                for item in entries:
                    name = item.name.lower()
                    if name in {"pyvenv.cfg", "python.exe", "conda-meta", "pythonw.exe", "lib"}:
                        names.add(name)
                    if name in {"$recycle.bin", "system volume information", ".git", ".hg"}:
                        continue
                    if item.is_dir(follow_symlinks=False):
                        if os.name == "nt" and item.stat(follow_symlinks=False).st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                            continue
                        children.append(item.path)
        except OSError:
            errors += 1
            continue
        if "pyvenv.cfg" in names or "conda-meta" in names or {"python.exe", "lib"} <= names:
            found(path)
        # A Conda package cache contains unpacked copies, not environments.
        for child in children:
            name = os.path.basename(child).lower()
            if name == "pkgs" and "conda-meta" in names:
                continue
            if name in {"lib", "scripts", "include", "library", "conda-meta"} and ("pyvenv.cfg" in names or "conda-meta" in names):
                continue
            stack.append(child)
    return dict(folders=count, errors=errors, cancelled=stopped())


if __name__ == "__main__":
    results = []
    def collect(path):
        results.append(path)
        if len(results) % 10 == 0:
            save("initial.json", results)
    print(scan(sys.argv[1:], collect))
    save("initial.json", results)
    print(len(results))
