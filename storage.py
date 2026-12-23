"""Read only package manifests. Do not follow manifest paths outside an environment."""
import csv
import json
import os
from pathlib import Path

from inventory import norm, packages, ROAM


def duplicates(envs):
    groups = {}
    for env in envs:
        for item in packages(env):
            if not item["version"]:
                continue
            k = norm(item["name"]), item["version"]
            group = groups.setdefault(k, dict(name=item["name"], version=k[1], copies=[]))
            group["copies"].append(dict(id=env["id"], source=item["source"]))
    return sorted((g for g in groups.values() if len(g["copies"]) > 1),
                  key=lambda g: (-len(g["copies"]), g["name"].lower()))


def manifests(env, item):
    root = Path(env["path"])
    name, version = norm(item["name"]), item["version"]
    if item["source"] == "conda":
        for p in (root / "conda-meta").glob("*.json"):
            parts = p.stem.rsplit("-", 2)
            if len(parts) == 3 and norm(parts[0]) == name and parts[1] == version:
                return root, json.loads(p.read_text(encoding="utf-8")).get("files", [])
    else:
        if item["source"] == "user":
            root = ROAM / ("Python/Python" + "".join(env["version"].split(".")[:2]))
        site = root / "Lib/site-packages" if item["source"] != "user" else root / "site-packages"
        for p in site.glob("*.dist-info"):
            n, _, v = p.stem.partition("-")
            if norm(n) == name and v == version:
                with (p / "RECORD").open(encoding="utf-8", newline="") as f:
                    return site, [row[0] for row in csv.reader(f) if row]
    return root, []


def measure(envs, name, version):
    rows, seen = [], set()
    for env in envs:
        item = next((p for p in packages(env) if norm(p["name"]) == norm(name)
                     and p["version"] == version), None)
        if not item:
            continue
        row = dict(id=env["id"], size=0, linked=0, files=0, skipped=0)
        rows.append(row)
        try:
            base, files = manifests(env, item)
            base = base.resolve()
            for filename in set(files):
                try:
                    rel = Path(filename)
                    if rel.anchor or ".." in rel.parts:
                        row["skipped"] += 1
                        continue
                    p = base / rel
                    if not p.resolve().is_relative_to(base) or not p.is_file():
                        row["skipped"] += 1
                        continue
                    st = os.stat(p)
                    ident = (st.st_dev, st.st_ino) if st.st_ino else str(p.resolve())
                    row["files"] += 1
                    row["size"] += st.st_size
                    if st.st_nlink > 1 or ident in seen:
                        row["linked"] += st.st_size
                    seen.add(ident)
                except (OSError, RuntimeError, ValueError):
                    row["skipped"] += 1
        except (OSError, ValueError, csv.Error):
            row["skipped"] += 1
    return rows
