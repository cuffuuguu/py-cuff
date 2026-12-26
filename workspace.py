"""Map environment roots to their project files without reading file contents."""
from layout import WINDOWS
import os
import socket
import threading
import time
from pathlib import Path

from discovery import config_file, key, load, save, scan, drives
from inventory import HOME, ROAM, candidates, describe


def paths():
    result, seen = [], set()
    for i, folder in enumerate(os.get_exec_path(), 1):
        if not folder:
            continue
        p = Path(os.path.expandvars(folder.strip('"')))
        remote = str(p).startswith("\\\\")
        valid = not remote and os.path.isdir(p)
        commands = [] if not valid else [n for n in ("python", "python3", "py", "conda", "pip", "uv", "uvx")
                                         if ((os.path.isfile(p / (n + ".exe")) or os.path.isfile(p / (n + ".bat")))
                                             if WINDOWS else (p/n).is_file() and os.access(p/n, os.X_OK))]
        result.append(dict(order=i, path=str(p), commands=commands, duplicate=key(p) in seen,
                           issue="網路路徑" if remote else "" if valid else "無法存取"))
        seen.add(key(p))
    return result


def globals_dirs():
    if not WINDOWS:
        config = Path(os.environ.get("XDG_CONFIG_HOME") or HOME / ".config")
        return [HOME, HOME / ".pip", HOME / ".conda", HOME / ".pyenv",
                config / "pip", config / "uv", config / "conda", Path("/etc/uv"), Path("/etc/conda")]
    return [HOME, HOME / "pip", ROAM / "pip", ROAM / "uv", ROAM / "conda", HOME / ".config/uv",
            HOME / ".conda", HOME / ".config/conda", HOME / ".config/pip", HOME / ".pyenv/pyenv-win",
            Path(os.environ.get("PROGRAMDATA", "C:/ProgramData")) / "pip",
            Path(os.environ.get("PROGRAMDATA", "C:/ProgramData")) / "conda"]


def related_files(folder):
    try:
        return [p for p in folder.iterdir() if config_file(p.name) and p.is_file()]
    except OSError:
        return []


def file_entry(p, scope):
    return dict(name=p.name, path=str(p), scope=scope, modified=int(p.stat().st_mtime))


def project_for(p):
    if (p / "pyvenv.cfg").is_file():
        parent = p.parent
        if p.name == "env" and parent.name.startswith("shared-") and (parent / "packages.in").is_file():
            return p
        if parent.name.lower() in ("venvs", ".virtualenvs", "envs"):
            return p
        if p.name.lower() in (".venv", "venv", ".env", "env") or related_files(parent):
            return parent
    return p


def collect(known):
    envs, projects, configs, seen = [], {}, {}, set()
    global_paths = {key(p) for p in globals_dirs()}

    def register(folder):
        k = key(folder)
        if k not in projects:
            projects[k] = []
            for f in related_files(folder):
                scope = "全域" if k in global_paths else "專案"
                try:
                    configs[str(f)] = file_entry(f, scope)
                    projects[k].append(str(f))
                except OSError:
                    continue
        return projects[k]

    for folder in globals_dirs():
        register(folder)
    for raw in known:
        try:
            p = Path(raw).resolve()
            if key(p) in seen or not p.is_dir():
                continue
            seen.add(key(p))
            env = describe(p)
            if not env:
                register(p)
                continue
            project = project_for(p)
            own = register(p)
            for f in own:
                configs[f]["scope"] = "環境"
            files = list(dict.fromkeys(register(project) + own))
            uv = False
            if env["kind"] == "venv":
                uv = any(line.strip().startswith("uv =") for line in
                         (p / "pyvenv.cfg").read_text(encoding="utf-8", errors="replace").splitlines())
                uv |= project != p and (project / "uv.lock").is_file()
            env.update(project=str(project), files=files, tool="uv" if uv else env["kind"],
                       uvProject=uv and p.name == ".venv" and (project / "pyproject.toml").is_file())
            envs.append(env)
        except (OSError, RuntimeError, ValueError):
            continue
    for name in ("PIP_CONFIG_FILE", "CONDARC", "UV_CONFIG_FILE"):
        if os.environ.get(name):
            p = Path(os.environ[name])
            if p.is_absolute() and p.is_file():
                configs[str(p)] = file_entry(p, "全域")
    linked = {key(e[f]) for e in envs for f in ("path", "project")}
    unlinked = [str(Path(files[0]).parent) for k, files in projects.items()
                if k not in linked and k not in global_paths and files]
    envs.sort(key=lambda e: (["uv", "venv", "conda", "system"].index(e["tool"]), e["name"].lower()))
    return dict(envs=envs, configs=list(configs.values()), unlinked=unlinked)


class Workspace:
    def __init__(self):
        self.drives = sorted(drives(), key=lambda d: d[0] != "E")
        self.options = load("options.json", {"pins": [], "tools": {}})
        self.lock = threading.RLock()
        self.stop = threading.Event()
        self.status = {}
        self.known = set(load("index.json", []))
        self.revision = 0
        self.refresh()

    def refresh(self):
        with self.lock:
            self.known = {str(p) for p in [*self.known, *load("index.json", []), *candidates()] if os.path.isdir(p)}
            self.data = collect(self.known)
            self.revision += 1
            save("index.json", sorted(self.known))

    def snapshot(self):
        from operations import tool_path
        with self.lock:
            return dict(**self.data, **self.options, revision=self.revision, drives=self.drives,
                        windows=WINDOWS, host=socket.gethostname(), home=str(HOME), paths=paths(),
                        resolved={k: tool_path(k, self.options["tools"]) for k in ("uv", "conda")},
                        variables={k: os.environ[k] for k in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV",
                                   "CONDA_PREFIX", "UV_PYTHON", "UV_PROJECT_ENVIRONMENT", "UV_CACHE_DIR",
                                   "PIP_CONFIG_FILE", "CONDARC", "UV_CONFIG_FILE") if k in os.environ})

    def environment(self, ident):
        return next(e for e in self.data["envs"] if e["id"] == ident)

    def start_scan(self, folder):
        with self.lock:
            if self.status.get("active"):
                raise ValueError("掃描進行中。")
            roots = [folder] if folder else self.drives
            if folder and (not Path(folder).is_absolute() or not Path(folder).is_dir()):
                raise ValueError("找不到指定目錄，請輸入完整路徑。")
            self.status = dict(active=True, folders=0, path=roots[0], found=0)
            self.stop.clear()

        def work():
            found = set()
            def progress(path, count, errors):
                self.status = dict(active=True, path=path, folders=count, errors=errors, found=len(found))
            try:
                result = scan(roots, found.add, self.stop.is_set, progress)
                with self.lock:
                    self.known.update(found)
                    self.refresh()
                    self.options["last"] = int(time.time())
                    if not folder and not result["cancelled"]:
                        self.options["full"] = True
                    save("options.json", self.options)
                    self.status = dict(active=False, found=len(found), **result)
            except Exception as exc:
                self.status = dict(active=False, error=str(exc))
        threading.Thread(target=work, daemon=True).start()
