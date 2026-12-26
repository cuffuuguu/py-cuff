"""Short-lived uv environments for trusted scripts, not an OS security boundary."""
from layout import BIN
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from discovery import load
from gpu import session_env
from inventory import PROTECTED_SOURCE, describe, environment_id, protected_source
from operations import package_env, tool_path
from project_context import create_layer, project, resolve
from project_sync import prepare, register_packages


def _source(options):
    """Only use the configured shared venv. Do not index or adopt the current project."""
    ident = options.get("shared")
    if not ident:
        return None
    for path in load("index.json", []):
        if environment_id(path) == ident:
            root = Path(path)
            if root.is_absolute() and not str(root).startswith("\\\\") and root.resolve() == root:
                env = describe(root)
                if env and env["kind"] == "venv" and not env["issue"]:
                    return env
    raise ValueError("共用套件來源已失效。")


def _requests(values):
    if not values:
        return []
    try:
        from packaging.requirements import Requirement
    except ImportError:
        from pip._vendor.packaging.requirements import Requirement
    specs = []
    for value in values:
        try:
            req = Requirement(value)
            if req.url or any(c in value for c in "\r\n"):
                raise ValueError()
        except ValueError:
            raise ValueError("--with 請使用套件名稱與版本條件。") from None
        specs.append(str(req))
    return specs


def _guard_args(args, *, direct=False):
    """Catch package-manager mistakes without interpreting the script's own flags."""
    for i, arg in enumerate(args):
        if arg in ("-c", "-", "--") or not arg.startswith("-"):
            break
        if arg == "-m" or arg.startswith("-m"):
            rest = args[i+1:] if arg == "-m" else [arg[2:], *args[i+1:]]
            if not rest or rest[0] not in ("pip", "pip.__main__", "uv", "ensurepip"):
                break
            if direct and (rest[0] == "ensurepip" or any(v in rest for v in
                           ("install", "uninstall", "sync", "add", "remove", "upgrade"))):
                raise ValueError(PROTECTED_SOURCE)
            for option in rest[1:]:
                if (option.split("=", 1)[0] in ("--target", "--prefix", "--root", "--user",
                        "--python", "--system", "--project", "--directory", "--global", "-p")
                        or option.startswith("-t") or (option.startswith("-p") and rest[0] == "uv")):
                    raise ValueError("請勿將套件安裝到其他環境。")
            break


def _session(child, toolkit):
    env = package_env(session_env(child, toolkit))
    target = child["path"]
    # CreateProcess can skip a local pip.cmd and run pip.exe from a later
    # PATH entry. Ask pip itself to use the selected venv, including in subprocesses.
    env.update(VIRTUAL_ENV=target, UV_PROJECT_ENVIRONMENT=target, UV_PYTHON=child["exe"],
               PYTHONDONTWRITEBYTECODE="1", PYTHONNOUSERSITE="1",
               PIP_PYTHON=child["exe"], PIP_REQUIRE_VIRTUALENV="1", PIP_CONFIG_FILE=os.devnull)
    return env


def experiment(folder, args, extras=(), *, source=None, toolkit=""):
    """Run Python in the caller's directory. Only the venv lives in temporary storage."""
    from changes import observe
    if not args:
        raise ValueError("py-cuff sandbox run [--with PACKAGE] SCRIPT [ARGS ...]")
    cwd = Path(folder).resolve(strict=True)
    if not cwd.is_dir():
        raise ValueError("請指定已存在的專案資料夾。")
    _guard_args(args, direct=source is not None)
    specs = _requests(extras)
    options = load("options.json", {})
    uv = tool_path("uv", options.get("tools", {}))
    if not uv:
        raise ValueError("找不到 uv，請在「路徑管理」指定位置。")
    if source is None:
        source = _source(options)
    with TemporaryDirectory(prefix="py-cuff-sandbox-") as scratch:
        root = Path(scratch).resolve()
        target = root / "env"
        child = create_layer(uv, target, source)
        if source:
            register_packages(Path(source["path"]), target)
        env = _session(child, toolkit)
        env.update(UV_NO_CONFIG="1", UV_NO_PROJECT="1", UV_PYTHON_DOWNLOADS="never",
                   UV_NO_BUILD="1", UV_LINK_MODE="copy", PIP_DISABLE_PIP_VERSION_CHECK="1")
        env["PATH"] = os.pathsep.join([str(target / BIN), str(Path(uv).parent), env["PATH"]])
        if specs:
            with observe(cwd, "sandbox --with", temporary=target):
                subprocess.run([uv, "pip", "install", "--no-config", "--no-build",
                                "--no-python-downloads", "--python", child["exe"], *specs],
                               env=env, cwd=root, check=True, stdout=sys.stderr)
        with observe(cwd, "sandbox run", temporary=target) as result:
            result[0] = subprocess.call([child["exe"], "-B", *args], env=env, cwd=cwd)
        return result[0]


def run_project(folder, args):
    """A first run must never link a blank directory directly to the shared interpreter."""
    from changes import ensure_checkpoint
    options = load("options.json", {})
    state = project(folder, options=options)
    first = state["source"] == "none" and not state["local"]
    if first:
        prepare(folder, checkpoint=True)
        options = load("options.json", {})
    env, toolkit = resolve(folder)
    if protected_source(env, options, load("index.json", [])):
        return experiment(folder, args, source=env, toolkit=toolkit)
    _guard_args(args)
    if not first and Path(env["path"]) in (Path(state["project"])/".venv", Path(state["project"])/"venv"):
        ensure_checkpoint(state["project"], env["path"])
    variables = _session(env, toolkit) if env["kind"] == "venv" else session_env(env, toolkit)
    return subprocess.call([env["exe"], *args], env=variables, cwd=Path(folder).resolve())
