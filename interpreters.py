"""Preview interpreter dependencies before using the owning package manager."""
from layout import WINDOWS, BIN, PYTHON, UV, VENV_PY
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import discovery
from discovery import key
from inventory import LOCAL, ROAM, HOME, children, environment_id, packages
from operations import tool_path
import records
import runtime_upgrade


def _canonical(path):
    return key(Path(path).resolve())


def _local(value):
    """Accept absolute local paths, never follow a network path from a config file."""
    p = Path(value.strip().strip('"'))
    return p.is_absolute() and not str(p).startswith("\\\\")


def _references(cfg):
    fields = {}
    with cfg.open(encoding="utf-8-sig", errors="replace") as f:
        for line in f:
            name, _, value = line.partition("=")
            fields[name.strip().lower()] = value.strip().strip('"')
    refs = {}
    for name in ("home", "base-executable", "executable", "base-prefix", "base-exec-prefix"):
        value = fields.get(name)
        if value and _local(value):
            p = Path(value)
            if p.suffix.lower() == ".exe" or (not WINDOWS and p.name.startswith("python") and p.parent.name=="bin"):
                p = p.resolve().parent
            refs[_canonical(p)] = name
    return refs


def _short(version):
    return ".".join(version.split(".")[:2])


def _matches(version, desired):
    return bool(version and desired and (version == desired or version.startswith(desired+".")
                                        or desired.startswith(version+".")))


def _roots(ws, profiles):
    roots = {Path(e["path"]) for e in ws.data["envs"] if e["kind"] == "venv"}
    # Include environments created since the last scan in known projects.
    parents = {Path(p) for p in ws.known if _local(p)}
    parents.update(Path(p["path"]) for p in profiles if _local(p["path"]))
    parents.update(Path(e["project"]) for e in ws.data["envs"] if e["kind"] == "venv")
    parents.add(Path.cwd())
    for parent in (ROAM/"uv/tools", HOME/".local/share/uv/tools", HOME/".local/share/pipx/venvs",
                   HOME/"pipx/venvs", HOME/".pyenv/pyenv-win/versions"):
        parents.update(children(parent))
    for name in ("UV_TOOL_DIR", "WORKON_HOME"):
        if _local(os.environ.get(name, "")):
            parents.update(children(Path(os.environ[name])))
    parents.update(children(discovery.CACHE/"runtimes"))
    parents.update(children(HOME/".py-cuff"))
    parents.update(children(runtime_upgrade.BASE/"envs"))
    if _local(os.environ.get("UV_PROJECT_ENVIRONMENT", "")):
        parents.add(Path(os.environ["UV_PROJECT_ENVIRONMENT"]))
    active = os.environ.get("VIRTUAL_ENV")
    if active and _local(active):
        roots.add(Path(active))
    for parent in parents:
        if os.path.isfile(parent/"pyvenv.cfg"):
            roots.add(parent)
        for name in (".venv", "venv", "env", ".env"):
            sub = parent/name
            if os.path.isfile(sub/"pyvenv.cfg"):
                roots.add(sub)
    return roots


def usage(ws, env):
    root = _canonical(env["path"])
    profiles = ws.options.get("profiles", [])
    known = {key(e["path"]):e for e in ws.data["envs"]}
    confirmed, possible, pins, graph = [], [], [], {}
    ancestors = {root: 0, key(Path(root)/BIN): 0}
    for path in sorted(_roots(ws, profiles)):
        try:
            p = path.resolve()
            refs = _references(p/"pyvenv.cfg")
            exe = p/VENV_PY
            if exe.is_symlink():
                refs[_canonical(exe.resolve().parent)] = PYTHON
            graph[key(p)] = (p, refs)
        except (OSError, RuntimeError, ValueError):
            possible.append(dict(path=str(path), reason="無法讀取環境設定"))
    # A virtualenv can point at another venv's Scripts directory.
    changed = True
    while changed:
        changed = False
        for location, (p, refs) in graph.items():
            if location in ancestors:
                continue
            matched = next((r for r in refs if r in ancestors), None)
            if matched:
                depth = ancestors[matched]+1
                ancestors[location] = ancestors[key(p/BIN)] = depth
                row = known.get(location, {})
                confirmed.append(dict(id=environment_id(p), path=str(p), name=row.get("name",p.name),
                                      project=row.get("project",str(p.parent)), via=refs[matched], depth=depth))
                changed = True
    for location, (p, refs) in graph.items():
        if location in ancestors:
            continue
        if not refs or not any((Path(d)/PYTHON).is_file() or (not WINDOWS and (Path(d)/"python3").is_file()) for d in refs):
            ver = known.get(location, {}).get("version", "")
            if not ver or _matches(env["version"], ver):
                possible.append(dict(path=str(p), reason="無法確認基底 Python"))
    ids = {env["id"], *(r["id"] for r in confirmed)}
    projects = [p["path"] for p in profiles if p["id"] in ids]
    for item in ws.data.get("configs", []):
        if item["name"].lower() != ".python-version":
            continue
        try:
            p = Path(item["path"])
            for line in p.read_text(encoding="utf-8-sig").splitlines():
                spec = line.partition("#")[0].strip().removeprefix("cpython-")
                if re.fullmatch(r"3(?:\.\d+){0,2}", spec) and _matches(env["version"], spec):
                    pins.append(str(p))
                    break
        except (OSError, UnicodeError):
            continue
    return dict(environments=confirmed, projects=sorted(set(projects)),
                uncertain=possible, pins=sorted(set(pins)))


def _windows_codes(env):
    """Correlate PEP 514 InstallPath with one PSF bundle in the same registry hive."""
    if os.name != "nt":
        return set()
    import winreg
    version = env["version"]
    short = _short(version)
    codes = set()
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        registered = False
        views = (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY)
        for view in views:
            try:
                with winreg.OpenKey(hive, rf"Software\Python\PythonCore\{short}\InstallPath",
                                    0, winreg.KEY_READ | view) as reg:
                    path = winreg.QueryValue(reg, "")
                    if _local(path) and _canonical(path) == key(env["path"]):
                        registered = True
            except OSError:
                continue
        if not registered:
            continue
        for view in views:
            try:
                with winreg.OpenKey(hive, r"Software\Microsoft\Windows\CurrentVersion\Uninstall",
                                    0, winreg.KEY_READ | view) as parent:
                    for i in range(winreg.QueryInfoKey(parent)[0]):
                        code = winreg.EnumKey(parent, i)
                        if not re.fullmatch(r"\{[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}\}", code):
                            continue
                        try:
                            with winreg.OpenKey(parent, code) as item:
                                def get(name):
                                    return winreg.QueryValueEx(item, name)[0]
                                if (get("Publisher") == "Python Software Foundation"
                                        and get("DisplayName") == f"Python {version} (64-bit)"
                                        and get("BundleProviderKey") == "CPython-" + short):
                                    codes.add(code)
                        except OSError:
                            continue
            except OSError:
                continue
    return codes


def _provider(env, tools):
    p = Path(env["path"])
    if p.parent == runtime_upgrade.BASE / "python":
        return "py-cuff", []
    # Never match a bundled interpreter by just its basename or version.
    uvroot = Path(os.environ.get("UV_PYTHON_INSTALL_DIR") or ROAM/"uv/python")
    if (_local(str(uvroot)) and p.parent == uvroot.resolve()
            and re.fullmatch(r"cpython-3\.\d+\.\d+-" + (r"windows-(?:x86_64|aarch64|x86)-none"
                              if WINDOWS else r"linux-(?:x86_64|aarch64)-(?:gnu|musl)"), p.name)
            and p.name.split("-")[1] == env["version"]):
        uv = tool_path("uv", tools)
        if (uv and Path(uv).is_absolute() and Path(uv).name.lower()==UV
                and (tools.get("uv") or Path(uv).parent.resolve() != Path.cwd().resolve())):
            return "uv", [str(uv), "python", "uninstall", "--offline", "--no-config",
                          "--install-dir", str(p.parent), p.name]
        return "uv", []
    if not WINDOWS:
        return "system", []
    codes = _windows_codes(env)
    if len(codes) == 1:
        winget = LOCAL / "Microsoft/WindowsApps/winget.exe"
        if winget.is_file():
            return "WinGet", [str(winget), "uninstall", "--product-code", next(iter(codes)),
                              "--exact", "--source", "winget", "--interactive"]
        return "WinGet", []
    return "其他或內嵌", []


def select(ws, value):
    value = value.strip().strip('"')
    matches = []
    for e in ws.data["envs"]:
        if e["kind"] != "system":
            continue
        if (value == e["id"] or value == e["version"] or value == _short(e["version"])
                or (_local(value) and (key(value) == key(e["exe"]) or _canonical(value) == key(e["path"])))):
            matches.append(e)
    if len(matches) != 1:
        raise ValueError("找不到唯一安裝，請用 py-cuff python list 的 ID 或完整路徑。")
    return matches[0]


def preview(ws, ident):
    if ws.status.get("active"):
        raise ValueError("請等待掃描完成。")
    ws.refresh()
    env = select(ws, ident)
    root = Path(env["path"])
    usage_info = usage(ws,env)
    provider, argv = _provider(env,ws.options.get("tools",{}))
    reasons, notes = [], []
    if provider == "py-cuff":
        reasons.append("目前使用中或受保護的 Python。")
    elif not argv:
        reasons.append("無法確認原生解除安裝方式，禁止直接刪除目錄。")
    active = [sys.executable,sys.prefix,sys.base_prefix,ws.options.get("aiRuntime",{}).get("executable")]
    active.extend(os.environ.get(k) for k in ("VIRTUAL_ENV","CONDA_PREFIX","PYTHONHOME"))
    if (provider != "py-cuff" and (env["current"] or env["id"] in (ws.options.get("shared"),ws.options.get("aiRuntime",{}).get("id"))
            or any(v and _local(v) and (Path(v).resolve()==root or root in Path(v).resolve().parents)
                   for v in active))):
        reasons.append("目前使用中或受保護的 Python。")
    if not env["version"] or env["issue"] or root.resolve()!=root:
        reasons.append("環境已變更或失效，請重新掃描。")
    if usage_info["environments"] or usage_info["projects"]:
        reasons.append("仍有環境或專案依賴此安裝，請先遷移或移除依賴。")
    if usage_info["uncertain"]:
        reasons.append("有環境無法確認來源，請先檢查。")
    if usage_info["pins"]:
        notes.append("版本檔只指定版本，未必指向此安裝。")
    if any(_local(x) and key(x.strip('"')) in (key(root), key(root/BIN)) for x in os.get_exec_path()):
        notes.append("此安裝位於 PATH，移除後指令順序可能改變。")
    user_bin = ROAM / ("Python/Python" + _short(env["version"]).replace(".","")) / "Scripts"
    if WINDOWS and (user_bin / "uv.exe").is_file():
        notes.append("這個 Python 版本的使用者目錄內有 uv，移除後可能要重裝 uv。")
    st = Path(env["exe"]).stat()
    info = dict(id=env["id"],name=env["name"],version=env["version"],exe=env["exe"],path=env["path"],
                manager=provider,cmd=subprocess.list2cmdline(argv),blocked=reasons,warnings=notes,
                scan=ws.options.get("last"),**usage_info)
    token = json.dumps([info,st.st_ino,st.st_size,st.st_mtime_ns,packages(env)],sort_keys=True)
    info["token"] = hashlib.sha256(token.encode()).hexdigest()
    return info


def remove(ws, data, output=print):
    with ws.lock:
        ws.options.update(discovery.load("options.json",{}))
        report = preview(ws, data["id"])
        if report["blocked"]:
            raise ValueError(" ".join(report["blocked"]))
        if data.get("token") != report["token"] or data.get("confirmation") != report["exe"]:
            raise ValueError("請重新檢查依賴並輸入完整的 Python 執行檔路徑。")
        env = ws.environment(report["id"])
        _, argv = _provider(env,ws.options.get("tools",{}))
        if not argv or subprocess.list2cmdline(argv) != report["cmd"]:
            raise ValueError("指令已變更，請重新預覽。")
        saved = records.snapshot(env,env["path"],"","解除安裝 Python 前",archive=records.package_origins(env))
        check = records.record(saved["key"])
        if not check or check["environment"] != env["path"] or check["packages"] != packages(env):
            raise ValueError("快照驗證失敗，已取消清理。")
        ws.options.update(discovery.load("options.json",{}))
        if preview(ws, env["id"])["token"] != report["token"]:
            raise ValueError("請重新檢查依賴並輸入完整的 Python 執行檔路徑。")
        result = subprocess.run(argv, shell=False, cwd=str(Path(argv[0]).parent),
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                encoding="utf-8",errors="replace",creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        output(result.stdout[-4000:])
        if result.returncode or os.path.lexists(env["exe"]):
            ws.refresh()
            raise ValueError("原生解除安裝未完成，請重新整理檢查。")
        ws.known.discard(env["path"])
        ws.options.update(discovery.load("options.json",{}))
        ws.options["pins"] = [i for i in ws.options.get("pins",[]) if i != env["id"]]
        discovery.save("options.json",ws.options)
        ws.refresh()


def display(report, t=str):
    print(f"Python {report['version']} / {t(report['manager'])}\n{report['exe']}")
    for label, rows in (("依賴環境",report["environments"]), ("已連結專案",report["projects"]),
                        ("版本檔提示",report["pins"]), ("待確認",report["uncertain"])):
        print(t(label),len(rows))
        for row in rows:
            print("  ",row if isinstance(row,str) else row["path"]+"  "+t(row.get("via") or row.get("reason")))
    print(t("僅涵蓋已索引與已知位置。移除前請重新掃描專案。"))
    for msg in report["warnings"]+report["blocked"]:
        print("!",t(msg))
    if report["cmd"]:
        print(report["cmd"])


def interactive_remove(ws, report, t=str):
    display(report,t)
    if report["blocked"]:
        raise ValueError("已阻止解除安裝。")
    typed = input(t("輸入完整的 Python 執行檔路徑確認，Enter 取消")+" ").strip().strip('"')
    if typed:
        remove(ws, dict(report,confirmation=typed))
        print(t("解除安裝完成。"))
