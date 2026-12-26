"""Create a single shared environment via uv. Never install into the old one."""
from layout import site_dir, VENV_PY
from pathlib import Path
import re
import secrets
import subprocess

import discovery
import runtime_upgrade
from discovery import save
from inventory import HOME, norm, packages
from operations import NAME, VERSION, run, tool_path
from records import before_link, snapshot
from compatibility import check, collect_constraints
from research import runtime, transition


def union(ws, selected=None):
    versions, excluded = {}, set()
    for env in ws.data["envs"]:
        if selected is not None and env["id"] not in selected:
            continue
        # Only Python distributions have a meaningful name in a Python package index.
        site = site_dir(env["path"])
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
            managed_torch = name == "torch" and Path(env["path"]) == runtime_upgrade.ENV
            if (not managed_torch and item["source"] != "conda" and name in metadata
                    and (metadata[name] / "direct_url.json").exists()):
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
        raise ValueError("請先在「路徑管理」設定 uv。")
    if env["issue"] or env["kind"] == "venv":
        raise ValueError("請使用可用的獨立 Python 或 Conda 解譯器。")
    tag = data.get("tag") or secrets.token_hex(5)
    if not re.fullmatch("[0-9a-f]{10}", tag):
        raise ValueError("無效的識別碼。")
    local = bool(data.get("local"))
    parent = discovery.CACHE / "runtimes" if local else HOME / ".py-cuff"
    root = parent / ("shared-" + tag)
    if root.exists():
        raise ValueError("此版本已經建立，請重新預覽。")
    source, lock, target = root / "packages.in", root / "requirements.txt", root / "env"
    selected = data.get("selected")
    if selected is not None and (not selected or not isinstance(selected, list) or
            set(selected) - {e["id"] for e in ws.data["envs"]}):
        raise ValueError("請選擇來源環境。")
    inventory = union(ws, selected)
    items = inventory["items"]
    rules, issues = collect_constraints(ws, env["version"], selected, items)
    # Include missing declared dependencies even when their old venv was incomplete.
    for name in rules:
        if name not in inventory["excluded"] and name not in {"pip", "conda", "python", "uv", "anaconda"} and NAME.fullmatch(name):
            items.setdefault(name, [])
    specs = requirements(items, data.get("rules", ""))
    active = {line.partition("==")[0] for line in specs.splitlines()}
    constraints = sorted({req for name in active for req in rules.get(name, []) if req.lower() != name})
    if constraints:
        specs += "\n".join(constraints) + "\n"
    py = str(target / VENV_PY)
    backend = data.get("backend", "")
    if backend and not re.fullmatch(r"auto|cpu|cu[0-9]{2,3}", backend):
        raise ValueError("請檢查 PyTorch 後端。")
    torch_flags = ["--torch-backend", backend] if backend and "torch" in active else []
    if backend == runtime_upgrade.BACKEND and "torch" in active:
        if not runtime_upgrade.WHEEL:
            raise ValueError("No pinned GPU wheel for this platform.")
        # Neither uv 0.12 nor 0.14 accepts cu135 as a --torch-backend value.
        if env["version"].split(".")[:2] != runtime_upgrade.PYTHON.split(".")[:2]:
            raise ValueError("此 cu135 發行檔需要 Python 3.15。")
        torch_flags = []
        specs += "torch @ " + runtime_upgrade.WHEEL + "\n"
    cache = ["--cache-dir", str(discovery.CACHE / "uv-cache")] if local else []
    commands = [
        [uv, "pip", "compile", "--python", env["exe"], "--upgrade", "--resolution", "highest",
         "--only-binary", ":all:", "--no-header", "--no-annotate", *cache, *torch_flags, str(source), "-o", str(lock)],
        [uv, "venv", "--no-project", "--python", env["exe"], *cache, str(target)],
        [uv, "pip", "sync", "--python", py, "--only-binary", ":all:", "--link-mode", "hardlink",
         *cache, *torch_flags, str(lock)],
        [uv, "pip", "check", "--python", py, *cache],
    ]
    return dict(cmd="\n".join(subprocess.list2cmdline(c) for c in commands),
                target=str(target), commands=commands, specs=specs, tag=tag, issues=issues, constraints=constraints,
                backend=backend if "torch" in active else "", local=local, selected=selected,
                excluded=inventory["excluded"], count=len(active))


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
        info = runtime(fresh)
        backend = plan.get("backend")
        if backend and backend != "auto" and info["backend"] != backend:
            raise ValueError("PyTorch 後端不符，保留舊連結。")
        # This is the default for new projects. Existing experiments stay pinned
        # until the user explicitly switches their individual project link.
        ws.options.update(discovery.load("options.json", {}))
        snapshot(fresh, target, "", "共用超集合")
        ws.options["shared"] = fresh["id"]
        ws.options["sharedSettings"] = dict(backend=backend, local=plan.get("local", False),
                                            selected=plan.get("selected"), python=env["id"])
        save("options.json", ws.options)
        ws.revision += 1
    output("\n共用環境已就緒。")


def use_shared(ws, folder, previous, toolkit, reviewed=False):
    shared = ws.options.get("shared")
    if not shared:
        raise ValueError("請先建立共用超集合。")
    fresh = ws.environment(shared)
    if not folder.is_absolute() or not folder.is_dir() or fresh["issue"]:
        raise ValueError("找不到專案或共用環境。")
    check(folder, fresh)
    warnings = transition(runtime(previous), runtime(fresh))
    if warnings and not reviewed:
        raise ValueError("請確認執行環境變更：" + ", ".join(warnings))
    before_link(ws, folder, "切換超集合前", previous)
    profiles = [p for p in ws.options.get("profiles", []) if Path(p["path"]) != folder]
    profiles.insert(0, dict(path=str(folder), id=shared, toolkit=toolkit))
    ws.options["profiles"] = profiles
    save("options.json", ws.options)
    ws.revision += 1
