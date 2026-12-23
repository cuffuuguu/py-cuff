"""Read only package manifests. Do not follow manifest paths outside an environment."""
import csv
import hashlib
import json
import os
import stat
from collections import defaultdict
from pathlib import Path

from inventory import norm, packages, ROAM


def _root(env, source):
    if source == "user":
        tag = "".join(env["version"].split(".")[:2])
        return ROAM / ("Python/Python" + tag)
    return Path(env["path"])


def duplicates(envs):
    groups, seen = {}, set()
    for env in envs:
        for item in packages(env):
            if not item["version"]:
                continue
            k = norm(item["name"]), item["version"]
            # The same per-user site may be visible to several interpreters.
            location = (k, _root(env, item["source"]))
            if location in seen:
                continue
            seen.add(location)
            group = groups.setdefault(k, dict(name=item["name"], version=k[1], copies=[]))
            group["copies"].append(dict(id=env["id"], source=item["source"]))
    return sorted((g for g in groups.values() if len(g["copies"]) > 1),
                  key=lambda g: (-len(g["copies"]), g["name"].lower()))


def manifests(env, item):
    root = _root(env, item["source"])
    name, version = norm(item["name"]), item["version"]
    if item["source"] == "conda":
        for p in (root / "conda-meta").glob("*.json"):
            parts = p.stem.rsplit("-", 2)
            if len(parts) == 3 and norm(parts[0]) == name and parts[1] == version:
                return root, json.loads(p.read_text(encoding="utf-8")).get("files", [])
    else:
        site = root / "Lib/site-packages" if item["source"] != "user" else root / "site-packages"
        for p in site.glob("*.dist-info"):
            n, _, v = p.stem.partition("-")
            if norm(n) == name and v == version:
                with (p / "RECORD").open(encoding="utf-8", newline="") as f:
                    return site, [row[0] for row in csv.reader(f) if row]
    return root, []


def _signature(st):
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns


def _digest(path, before, stop):
    digest = hashlib.sha256()
    with path.open("rb") as f:
        if _signature(os.fstat(f.fileno())) != before:
            return None
        for block in iter(lambda: f.read(1024 * 1024), b""):
            if stop():
                raise InterruptedError()
            digest.update(block)
        if _signature(os.fstat(f.fileno())) != before:
            return None
    return digest.digest()


def audit(envs, name, version, verify=False, stop=lambda:False, progress=lambda done,total:None):
    """Read manifests once, collapse aliases by file ID, hash only plausible pairs."""
    rows, seen, candidates = [], set(), defaultdict(dict)
    shared = verified = examined = 0
    locations = set()
    for env in envs:
        item = next((p for p in packages(env) if norm(p["name"]) == norm(name)
                     and p["version"] == version), None)
        if not item or _root(env, item["source"]) in locations:
            continue
        locations.add(_root(env, item["source"]))
        row = dict(id=env["id"], size=0, linked=0, files=0, skipped=0)
        rows.append(row)
        try:
            base, files = manifests(env, item)
            if base.resolve() != base.absolute():
                row["skipped"] += len(files)
                continue
            parents = {}
            for rel in set(map(Path, files)):
                if stop():
                    raise InterruptedError("已停止")
                try:
                    if rel.anchor or ".." in rel.parts or ":" in str(rel):
                        row["skipped"] += 1
                        continue
                    p = base / rel
                    if p.parent not in parents:
                        parents[p.parent] = p.parent.resolve() == p.parent
                    if not parents[p.parent]:
                        row["skipped"] += 1
                        continue
                    st = os.lstat(p)
                    if not stat.S_ISREG(st.st_mode) or getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                        row["skipped"] += 1
                        continue
                    ident = (st.st_dev, st.st_ino) if st.st_ino else str(p)
                    row["files"] += 1
                    row["size"] += st.st_size
                    if st.st_nlink > 1 or ident in seen:
                        row["linked"] += st.st_size
                    if ident in seen:
                        shared += st.st_size
                    seen.add(ident)
                    if verify and st.st_size and st.st_ino and st.st_nlink == 1:
                        candidates[(rel.as_posix(), st.st_size)][ident] = (p, _signature(st), row)
                except (OSError, RuntimeError, ValueError):
                    row["skipped"] += 1
        except InterruptedError:
            raise
        except (OSError, ValueError, csv.Error):
            row["skipped"] += 1
    total = sum(len(files) for files in candidates.values() if len(files) > 1)
    progress(0, total)
    for (_, length), files in candidates.items():
        if len({row["id"] for _, _, row in files.values()}) < 2:
            continue
        hashes = set()
        for path, signature, row in files.values():
            try:
                digest = _digest(path, signature, stop)
            except InterruptedError:
                raise
            except OSError:
                digest = None
            if not digest:
                row["skipped"] += 1
                continue
            examined += 1
            if examined % 64 == 0:
                progress(examined, total)
            if digest in hashes:
                verified += length
            hashes.add(digest)
    return dict(rows=rows, logical=sum(r["size"] for r in rows), shared=shared,
                verified=verified if verify else None, examined=examined)


def measure(envs, name, version):
    return audit(envs, name, version)["rows"]
