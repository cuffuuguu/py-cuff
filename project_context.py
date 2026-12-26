"""Explain a project's interpreter selection without importing its code or changing state."""
from layout import WINDOWS, prefix, site_dir
from pathlib import Path
import os

from discovery import key, load
from inventory import describe, environment_id
from workspace import related_files
from research import lock_status
from compatibility import check


def locate(folder, profiles):
    start = Path(folder).resolve(strict=True)
    if not start.is_dir():
        raise ValueError("請指定已存在的專案資料夾。")
    registered = {key(p["path"]) for p in profiles}
    for current in (start, *start.parents):
        if current == current.parent and current != start:
            break
        names = {p.name.lower() for p in related_files(current)}
        if (key(current) in registered or (current / ".git").exists()
                or names.intersection({"pyproject.toml","uv.lock","pipfile","setup.py","environment.yml",
                                       "environment.yaml","requirements.txt","requirements.in",".python-version"})
                or any((current / n / "pyvenv.cfg").is_file() for n in (".venv","venv",".env","env"))):
            return current
    return start


def project(folder, first_python="", options=None, envs=None):
    options = options if options is not None else load("options.json", {})
    profiles = options.get("profiles", [])
    root = locate(folder, profiles)
    link = next((p for p in profiles if key(p["path"]) == key(root)), None)
    configs = sorted(f.name for f in related_files(root))
    warnings, local = [], []
    for name in (".venv","venv",".env","env"):
        p = root / name
        if (p / "pyvenv.cfg").is_file():
            e = describe(p.resolve())
            if e:
                local.append(e)
            else:
                raise ValueError("專案環境與目前作業系統不相容，請使用另一個目錄。")
    selected = None
    source = "none"
    if link:
        source = "py-cuff"
        if envs is None:
            candidates = (p for p in load("index.json", []) if environment_id(p) == link["id"])
            selected = next((describe(p) for p in candidates), None)
        else:
            selected = next((e for e in envs if e["id"] == link["id"]), None)
        if not selected:
            warnings.append("原連結失效，請先確認專案環境。")
        elif any(selected["id"] != e["id"] for e in local):
            warnings.append("已有其他本機環境，請勿自動重建。")
    elif len(local) == 1:
        selected, source = local[0], "venv"
    elif len(local) > 1:
        warnings.append("找到多個虛擬環境，請先指定專案連結。")
    else:
        warnings.append("未辨識出專案環境，請先檢查可沿用環境。")
    data = dict(project=str(root), files=configs, lock=lock_status(root), source=source,
                shell=first_python, python="", local=[e["exe"] for e in local],
                toolkit=link.get("toolkit","") if link else "", issues=warnings,
                owners=[])
    if selected:
        data["owners"] = [p["path"] for p in profiles if p["id"] == selected["id"]]
        data["python"] = selected["exe"]
        if selected["issue"] or not os.path.isfile(selected["exe"]):
            warnings.append(selected["issue"] or "找不到 Python")
        else:
            if not first_python or key(first_python) != key(selected["exe"]):
                warnings.append("終端機 Python 與專案不同。")
            try:
                check(root, selected)
            except (ImportError, ValueError, OSError) as exc:
                warnings.append(str(exc))
            if len(data["owners"]) > 1 or selected["id"] == options.get("shared"):
                warnings.append("共用環境，變更套件會影響其他專案。")
    data["status"] = "review" if warnings else "matched"
    return data


def _bootstrap(ws, root, *, allow_project=False):
    """One offline starter environment for blank projects until a full build is selected."""
    import subprocess
    import sys
    from discovery import CACHE
    from operations import tool_path
    if not allow_project and (related_files(root) or (root / "src").exists() or any(root.glob("*.py"))):
        raise ValueError("請指定現有環境：py-cuff use <name-or-path>")
    target = CACHE / "runtimes" / "starter"
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        uv = tool_path("uv", ws.options.get("tools", {}))
        if uv:
            cmd = [uv, "venv", "--quiet", "--no-cache", "--no-project", "--offline", "--no-config", "--no-python-downloads",
                   "--python", sys.executable, str(target)]
        else:
            cmd = [sys.executable, "-I", "-m", "venv", str(target)]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=sys.stderr)
    env = describe(target)
    if not env or env["issue"] or env["kind"] != "venv":
        raise ValueError("環境已失效，請重新掃描。")
    ws.known.add(str(target))
    ws.refresh()
    ws.options["shared"] = env["id"]
    return ws.environment(env["id"])


def shared_venv(ws, folder, *, automatic=False):
    """Create a new uv venv. Only imports are inherited, never project files or scripts."""
    from compatibility import deps
    from discovery import save
    from inventory import norm, packages
    from operations import tool_path
    from records import before_link

    root = Path(folder).resolve(strict=True)
    if not root.is_dir() or root in (root.parent, Path.home()) or str(root).startswith("\\\\"):
        raise ValueError("請指定已存在的專案資料夾。")
    target = root / ".venv"
    links = ws.options.get("profiles", [])
    link = next((p for p in links if key(p["path"]) == key(root)), None)
    shared = ws.options.get("shared")
    if (os.path.lexists(target) or any((root / n / "pyvenv.cfg").is_file()
                                     for n in ("venv", "env", ".env"))
            or (root / "pyvenv.cfg").exists() or (link and link["id"] != shared)):
        raise ValueError("此專案已有環境或連結，未覆寫。")
    source = next((e for e in ws.data["envs"] if e["id"] == shared), None)
    if not source or source["kind"] != "venv" or source["issue"] or not source["version"]:
        raise ValueError("請先選擇有效的共用 venv。")
    parent = Path(source["path"])
    installed = {norm(p["name"]): p["version"] for p in packages(source)}
    requirements, issues = ([], []) if automatic else deps(root, source["version"], installed)
    for req in requirements:
        version = installed.get(norm(req.name))
        if version and not req.specifier.contains(version, prereleases=True):
            issues.append(f"{req} ({version})")
    if issues:
        raise ValueError("此專案需保留獨立環境：" + "、".join(issues[:8]))
    uv = tool_path("uv", ws.options.get("tools", {}))
    if not uv:
        raise ValueError("找不到 uv，請在「路徑管理」指定位置。")
    if link:
        before_link(ws, root, "變更連結前")
    child = create_layer(uv, target, source)
    ws.known.add(str(target))
    ws.refresh()
    if link:
        link["id"] = child["id"]
        save("options.json", ws.options)
    return dict(python=child["exe"], shared=str(parent), id=child["id"])


def create_layer(uv, target, source=None):
    """Create a uv environment without touching the workspace index or project links."""
    import subprocess
    import sys
    if source:
        parent = Path(source["path"])
        site = site_dir(parent)
        if (source["kind"] != "venv" or source["issue"] or not site.is_dir()
                or not parent.is_absolute() or parent in target.parents
                or str(parent).startswith("\\\\") or any(c in str(parent) for c in os.pathsep + "\r\n")
                or (site / "py-cuff-shared.pth").exists()):
            raise ValueError("請先選擇有效的共用 venv。")
    exe = source["exe"] if source else sys.executable
    # Reserve an empty directory so uv can never replace an existing venv.
    target.mkdir()
    variables = {k: v for k, v in os.environ.items()
                 if not k.upper().startswith(("UV_", "PYTHON", "VIRTUAL_ENV"))}
    try:
        subprocess.run([uv, "venv", "--offline", "--no-config", "--no-project", "--quiet",
                        "--no-python-downloads", "--python", exe, str(target)],
                       cwd=Path(exe).parent, env=variables, check=True)
    except (OSError, subprocess.CalledProcessError):
        try:
            target.rmdir()  # only if still empty
        except OSError:
            pass
        raise
    child = describe(target)
    local = site_dir(target)
    if (not child or child["issue"] or child["kind"] != "venv" or not local.is_dir()
            or local.resolve() != local
            or (source and child["version"].split(".")[:2] != source["version"].split(".")[:2])):
        raise ValueError("環境已失效，請重新掃描。")
    if source:
        with (local / "py-cuff-shared.pth").open("x", encoding="utf-8") as f:
            f.write(str(site) + "\n")
    # CUDA wheels look under sys.prefix. Make the parent's DLLs visible only
    # to this interpreter and its children, including direct IDE invocations.
    bins = [str(p) for p in sorted((site / "nvidia").glob("*/bin*")) if p.is_dir()] if source else []
    bins += [str(Path(p) / "x86_64") for p in bins if (Path(p) / "x86_64").is_dir()]
    if WINDOWS and bins:
        with (local / "sitecustomize.py").open("x", encoding="utf-8") as f:
            f.write("import os\n")
            f.write(f"_dirs = [p for p in {ascii(bins)} if os.path.isdir(p)]\n")
            f.write("if not os.path.isdir(os.path.join(os.path.dirname(__file__), 'torch')):\n")
            f.write("    os.environ['PATH'] = os.pathsep.join(dict.fromkeys("
                    "_dirs + os.environ.get('PATH', '').split(os.pathsep)))\n")
    # An unseeded uv venv otherwise resolves pip from the global PATH.
    if not WINDOWS:
        for command in ("pip", "pip3"):
            wrapper = target / "bin" / command
            with wrapper.open("x", encoding="utf-8") as f:
                f.write('#!/bin/sh\nexec "$(dirname "$0")/python" -m pip "$@"\n')
            wrapper.chmod(0o755)
        return child
    for command, args in (("pip", "-m pip "), ("pip3", "-m pip "), ("python3", "")):
        with (target / "Scripts" / (command + ".cmd")).open("x", encoding="ascii") as f:
            f.write('@echo off\n"%~dp0python.exe" ' + args + '%*\n')
    return child


def resolve(folder=".", requested=None):
    from discovery import save, ROOT
    from workspace import Workspace
    options = load("options.json", {})
    profiles = options.get("profiles", [])
    root = locate(folder, profiles)
    if requested is None:
        state = project(root, options=options)
        if state["source"] != "none":
            if not state["python"]:
                raise ValueError("原連結失效，請先確認專案環境。")
            exe = Path(state["python"])
            where = prefix(exe)
            resolved = describe(where)
            if not resolved or resolved["issue"]:
                raise ValueError("環境已失效，請重新掃描。")
            return resolved, state["toolkit"]
        if state["local"]:
            raise ValueError("找到多個虛擬環境，請先指定專案連結。")
    if root == root.parent or root == Path.home() or root == ROOT:
        raise ValueError("請指定已存在的專案資料夾。")
    ws = Workspace()
    if requested is not None:
        path = Path(requested).expanduser()
        if path.is_absolute():
            if path.is_file() and path.name.lower().startswith("python"):
                path = prefix(path)
            if not describe(path):
                raise ValueError("環境已失效，請重新掃描。")
            ws.known.add(str(path.resolve()))
            ws.refresh()
            requested = environment_id(path.resolve())
        matches = [e for e in ws.data["envs"] if e["id"] == requested or e["name"].casefold() == requested.casefold()]
        if len(matches) != 1:
            raise ValueError("請指定唯一環境：py-cuff list")
        selected = matches[0]
    elif ws.options.get("shared"):
        selected = ws.environment(ws.options["shared"])
    else:
        selected = _bootstrap(ws, root)
    if selected["issue"]:
        raise ValueError(selected["issue"])
    check(root, selected)
    from records import before_link
    current = ws.options.get("profiles", [])
    existing = next((p for p in current if key(p["path"]) == key(root)), None)
    if existing and existing["id"] == selected["id"]:
        return selected, existing.get("toolkit", "")
    before_link(ws, root, "變更連結前")
    ws.options["profiles"] = [dict(path=str(root), id=selected["id"], toolkit="")] + [
        p for p in current if key(p["path"]) != key(root)]
    ws.known.add(str(root))
    ws.refresh()
    save("options.json", ws.options)
    return selected, ""
