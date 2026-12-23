"""Create a single shared environment via uv. Never install into the old one."""
from pathlib import Path
import re
import secrets
import subprocess

from discovery import save
from inventory import HOME, norm, packages
from operations import NAME, VERSION, run, tool_path
from records import before_link, snapshot
from compatibility import check, collect_constraints


def union(ws):
    versions, excluded = {}, set()
    for env in ws.data["envs"]:
        # Only Python distributions have a meaningful name in a Python package index.
        site = Path(env["path"]) / "Lib/site-packages"
        try:
            metadata = {norm(p.name.rsplit(".", 1)[0].split("-")[0]): p for p in site.iterdir()
                        if p.name.lower().endswith((".dist-info", ".egg-info"))}
        except OSError:
            metadata = {}
        for item in packages(env):
            name = norm(item["name"])
            if name in {"pip", "conda", "python", "uv", "anaconda"} or not NAME.fullmatch(name):
                continue
            if item["source"] == "conda" and name not in metadata:
                continue
            if item["source"] != "conda" and name in metadata and (metadata[name] / "direct_url.json").exists():
                excluded.add(name)
                continue
            versions.setdefault(name, set()).add(item["version"])
    return dict(items={k: sorted(versions[k]) for k in sorted(versions)},
                excluded=sorted(excluded - versions.keys()))


def requirements(items, overrides):
    specs = {name:name for name in items}
    for line in overrides.splitlines():
        rule = line.strip()
        if not rule:
            continue
        name, sep, version = rule.lstrip("-").partition("==")
        name = norm(name)
        if name not in items:
            raise ValueError(f"不在索引中的套件名稱：{name}")
        if rule.startswith("-") and not sep:
            specs.pop(name, None)
        elif sep and VERSION.fullmatch(version):
            specs[name] = name + "==" + version
        else:
            raise ValueError("每行請填 name==版本 或 -name。")
    if not specs:
        raise ValueError("沒有可解析的套件。")
    return "\n".join(sorted(specs.values())) + "\n"


def plan(ws, env, data):
    uv = tool_path("uv", ws.options["tools"])
    if not uv:
        raise ValueError("請先在「路徑管理」設定 uv.exe。")
    if env["issue"] or env["kind"] == "venv":
        raise ValueError("請使用可用的獨立 Python 或 Conda 解譯器。")
    tag = data.get("tag") or secrets.token_hex(5)
    if not re.fullmatch("[0-9a-f]{10}", tag):
        raise ValueError("無效的識別碼。")
    root = HOME / ".pydeck" / ("shared-" + tag)
    if root.exists():
        raise ValueError("此版本已經建立，請重新預覽。")
    source, lock, target = root / "packages.in", root / "requirements.txt", root / "env"
    rules, issues = collect_constraints(ws, env["version"])
    items = union(ws)["items"]
    specs = requirements(items, data.get("rules", ""))
    active = {line.partition("==")[0] for line in specs.splitlines()}
    constraints = sorted({req for name in active for req in rules.get(name, []) if req.lower() != name})
    if constraints:
        specs += "\n".join(constraints) + "\n"
    py = str(target / "Scripts/python.exe")
    commands = [
        [uv, "pip", "compile", "--python", env["exe"], "--upgrade", "--resolution", "highest",
         "--only-binary", ":all:", "--no-header", "--no-annotate", str(source), "-o", str(lock)],
        [uv, "venv", "--no-project", "--python", env["exe"], str(target)],
        [uv, "pip", "sync", "--python", py, "--only-binary", ":all:", str(lock)],
        [uv, "pip", "check", "--python", py],
    ]
    return dict(cmd="\n".join(subprocess.list2cmdline(c) for c in commands),
                target=str(target), commands=commands, specs=specs, tag=tag, issues=issues, constraints=constraints)


def build_shared(ws, env, job, plan, output):
    target = Path(plan["target"])
    root = target.parent
    root.mkdir(parents=True, exist_ok=False)
    (root / "packages.in").write_text(plan["specs"], encoding="utf-8")
    for stage, cmd in zip(("解析版本", "建立環境", "安裝套件", "檢查相依性"), plan["commands"]):
        job["stage"] = stage
        output("\n" + stage + "\n")
        run(env, cmd, output)
    with ws.lock:
        ws.known.add(str(target))
        ws.refresh()
        fresh = next(e for e in ws.data["envs"] if Path(e["path"]) == target)
        if fresh["issue"]:
            raise ValueError(fresh["issue"])
        old = ws.options.get("shared")
        profiles = ws.options.get("profiles", [])
        updated = []
        for p in profiles:
            if old and p["id"] == old:
                try:
                    check(p["path"], fresh)
                    before_link(ws, Path(p["path"]), "更新超集合前")
                    p = dict(p, id=fresh["id"])
                except ValueError as exc:
                    output(p["path"] + " 保留原環境：" + str(exc) + "\n")
            updated.append(p)
        ws.options["profiles"] = updated
        ws.options["shared"] = fresh["id"]
        save("options.json", ws.options)
        snapshot(fresh, target, "", "共用超集合")
        ws.revision += 1
    output("\n共用環境已就緒。")


def use_shared(ws, folder, previous, toolkit):
    shared = ws.options.get("shared")
    if not shared:
        raise ValueError("請先建立共用超集合。")
    fresh = ws.environment(shared)
    if not folder.is_absolute() or not folder.is_dir() or fresh["issue"]:
        raise ValueError("找不到專案或共用環境。")
    check(folder, fresh)
    before_link(ws, folder, "切換超集合前", previous)
    profiles = [p for p in ws.options.get("profiles", []) if Path(p["path"]) != folder]
    profiles.insert(0, dict(path=str(folder), id=shared, toolkit=toolkit))
    ws.options["profiles"] = profiles
    save("options.json", ws.options)
    ws.revision += 1
