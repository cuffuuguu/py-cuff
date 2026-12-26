"""Static project checks. Refuse automatic migration when requirements are ambiguous."""
from layout import site_dir
import sys
import re
from pathlib import Path

from inventory import packages, norm, shared_source


def deps(folder, python_version, installed_names=None, *, include_constraints=True):
    try:
        from packaging.requirements import Requirement
        from packaging.specifiers import SpecifierSet
    except ImportError:
        from pip._vendor.packaging.requirements import Requirement
        from pip._vendor.packaging.specifiers import SpecifierSet
    requested, issues = [], []
    folder = Path(folder)
    pin = folder / ".python-version"
    if pin.is_file():
        try:
            pins = [s.split("#")[0].strip() for s in pin.read_text(encoding="utf-8-sig").splitlines()]
            pins = [v for v in pins if v]
            if pins and not any(re.fullmatch(r"3\.\d+(?:\.\d+)?", v) and
                                (python_version == v or python_version.startswith(v + ".")) for v in pins):
                issues.append("請核對 .python-version")
        except (OSError, UnicodeError):
            issues.append("無法讀取 .python-version")
    py = folder / "pyproject.toml"
    if py.is_file():
        try:
            if sys.version_info >= (3, 11):
                import tomllib
            else:
                try:
                    import tomli as tomllib
                except ImportError:
                    from pip._vendor import tomli as tomllib
            doc = tomllib.loads(py.read_text(encoding="utf-8-sig"))
            meta = doc.get("project", {})
            if "dependencies" in meta.get("dynamic", []) or "poetry" in doc.get("tool", {}):
                issues.append("專案使用動態或 Poetry 相依性")
            if not SpecifierSet(meta.get("requires-python", "")).contains(python_version):
                issues.append("需要 Python " + meta["requires-python"])
            requested.extend(meta.get("dependencies", []))
        except (ImportError, OSError, ValueError, TypeError, AttributeError):
            issues.append("無法解析 pyproject.toml")
    if any((folder / name).exists() for name in ["Pipfile", "environment.yml", "environment.yaml"]):
        issues.append("請個別檢查 Pipfile 或 Conda YAML")
    constraints = []
    for name in ["requirements.txt", "requirements.in", "constraints.txt"]:
        f = folder / name
        if f.is_file():
            try:
                target = constraints if name == "constraints.txt" else requested
                target.extend(line.split(" #")[0].strip() for line in f.read_text(
                    encoding="utf-8-sig").splitlines() if line.strip() and not line.strip().startswith("#"))
            except (OSError, UnicodeError):
                issues.append("無法讀取 " + name)
    reqs = []
    for i, raw in enumerate(requested + (constraints if include_constraints else [])):
        try:
            req = Requirement(raw)
            if i >= len(requested) and installed_names is not None and norm(req.name) not in installed_names:
                continue
            if req.url:
                issues.append("外部來源 " + req.name)
                continue
            if req.marker:
                if "extra" in str(req.marker):
                    issues.append("條件式額外依賴 " + req.name)
                    continue
                if not req.marker.evaluate({"python_version":".".join(python_version.split(".")[:2]),
                                            "python_full_version":python_version}):
                    continue
            req.marker = None
            reqs.append(req)
        except Exception:
            issues.append("包含巢狀檔案、特殊參數或無法解析的需求")
    return reqs, sorted(set(issues))


def check(folder, env):
    installed = {}
    parent = shared_source(env["path"])
    if parent:
        if not (site_dir(parent)).is_dir():
            raise ValueError("共用套件來源已失效。")
        installed.update({norm(p["name"]):p["version"]
                          for p in packages(dict(path=str(parent), kind="venv"))})
    installed.update({norm(p["name"]):p["version"] for p in packages(env)})
    reqs, problems = deps(folder, env["version"], installed)
    for req in reqs:
        version = installed.get(norm(req.name))
        if not version or not req.specifier.contains(version, prereleases=True):
            problems.append(str(req) + "　目前 " + (version or "未安裝"))
    if problems:
        raise ValueError("此專案需保留獨立環境：" + "、".join(problems[:8]))


def collect_constraints(ws, version, selected=None, names=None):
    paths = {e["project"] for e in ws.data["envs"] if e["kind"] == "venv" and e["project"] != e["path"]
             and (selected is None or e["id"] in selected)}
    paths.update(p["path"] for p in ws.options.get("profiles", []) if selected is None or p["id"] in selected)
    rules, issues = {}, []
    for path in sorted(paths):
        reqs, problems = deps(path, version, names)
        if problems:
            issues.append(dict(path=path, reasons=problems))
            continue
        for req in reqs:
            rules.setdefault(norm(req.name), set()).add(str(req))
    return rules, issues
