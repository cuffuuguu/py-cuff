"""Register per-user source launchers on Windows or Linux."""
import ctypes
import json
import os
from pathlib import Path
import sys
import shlex
import subprocess

ROOT = Path(__file__).resolve().parent
SIGN = "@rem py-cuff managed launcher"
FILES = {"py-cuff.cmd":"", "py-cuff-tui.cmd":"tui ", "py-cuff-gui.cmd":"gui "}


def normalized(s):
    return os.path.normcase(os.path.normpath(os.path.expandvars(s.strip().strip('"'))))


def edit_path(raw, folder, remove=False):
    parts = raw.split(";") if raw else []
    present = any(normalized(v) == normalized(str(folder)) for v in parts)
    if remove:
        return ";".join(v for v in parts if normalized(v) != normalized(str(folder)))
    if present:
        return raw
    return ";".join(parts + [str(folder)])


def broadcast():
    result = ctypes.c_size_t()
    ctypes.windll.user32.SendMessageTimeoutW(0xffff, 0x001A, 0, "Environment", 2, 2500, ctypes.byref(result))


def linux(remove):
    from layout import DATA, VENV_PY
    from operations import tool_path
    folder = Path.home()/".local/bin"
    launchers = {folder/Path(name).stem:mode for name,mode in FILES.items()}
    marker = "# py-cuff managed launcher"
    for path in launchers:
        if os.path.lexists(path) and (path.is_symlink() or not path.is_file()
                or path.read_bytes().splitlines()[1:2] != [marker.encode()]):
            raise SystemExit(f"Refusing to overwrite {path}")
    if remove:
        for path in launchers:
            path.unlink(missing_ok=True)
        print("Removed launchers. Environments, checkpoints and settings were kept.")
        return
    uv = tool_path("uv", {})
    if not uv:
        raise SystemExit("Install uv first, then run python3 install.py.")
    python = Path(sys.executable)
    imports = "import packaging, send2trash" + (", tomli" if sys.version_info < (3,11) else "")
    if subprocess.run([python, "-I", "-c", imports], stderr=subprocess.DEVNULL).returncode:
        tools = DATA / "py-cuff/launcher"
        if not tools.exists():
            subprocess.run([uv, "venv", "--python", python, "--no-config", "--no-project",
                            "--offline", tools], check=True)
        python = tools / VENV_PY
        if not (tools/"pyvenv.cfg").is_file() or not python.is_file():
            raise SystemExit(f"Invalid launcher environment: {tools}")
        if subprocess.run([python, "-I", "-c", imports], stderr=subprocess.DEVNULL).returncode:
            subprocess.run([uv, "pip", "install", "--no-config", "--python", python,
                            "packaging", "send2trash", "tomli; python_version<'3.11'"], check=True)
    folder.mkdir(parents=True, exist_ok=True)
    entry = "import sys; sys.path.insert(0,sys.argv.pop(1)); import launcher; launcher.main()"
    for path, mode in launchers.items():
        cmd = shlex.join([str(python), "-I", "-B", "-c", entry, str(ROOT), *mode.split()])
        path.write_text(f'#!/bin/sh\n{marker}\nexec {cmd} "$@"\n', encoding="utf-8")
        path.chmod(0o755)
    print(f"Installed launchers in {folder}. Keep this checkout at {ROOT}.")
    if str(folder) not in os.get_exec_path():
        print('Add this to your shell profile and current shell: export PATH="$HOME/.local/bin:$PATH"')


def configure(remove=False):
    if os.name != "nt":
        return linux(remove)
    import winreg
    path = Path(os.environ["LOCALAPPDATA"]) / "Programs/py-cuff/bin"
    if ";" in str(path):
        raise SystemExit("The launcher directory cannot contain semicolons.")
    marker = path / "install.json"
    current = json.loads(marker.read_text(encoding="utf-8")) if marker.is_file() else {}
    if current and current.get("root") != str(ROOT):
        raise SystemExit("Another py-cuff installation owns this directory.")
    if remove and not current:
        print("No registered py-cuff installation.")
        return
    for file in FILES:
        dest = path / file
        if dest.exists() and not dest.read_bytes().startswith(SIGN.encode("ascii")):
            raise SystemExit("Existing launcher left unchanged: " + str(dest))
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_QUERY_VALUE | winreg.KEY_SET_VALUE) as reg:
        try:
            raw, kind = winreg.QueryValueEx(reg, "Path")
        except FileNotFoundError:
            raw, kind = "", winreg.REG_EXPAND_SZ
        if kind not in (winreg.REG_SZ, winreg.REG_EXPAND_SZ):
            raise SystemExit("Unsupported PATH registry type.")
        new = edit_path(raw, path, remove)
        if remove and not current.get("added"):
            new = raw
        if not remove:
            path.mkdir(parents=True, exist_ok=True)
            python = sys.executable
            if not python.isascii():
                python = os.path.join(os.environ["SYSTEMROOT"], "py.exe")
                if not os.path.isfile(python):
                    raise SystemExit("Use Python from an ASCII path, or install py.exe.")
            # The Unicode workspace path stays in JSON, outside cmd.exe parsing.
            boot = ('import sys,json,pathlib; '
                    "d=json.loads(pathlib.Path(sys.argv.pop(1)).read_text(encoding='utf-8')); "
                    "sys.path.insert(0,d['root']); import launcher; launcher.main()")
            for file, mode in FILES.items():
                code = (SIGN + "\r\n@echo off\r\nsetlocal DisableDelayedExpansion\r\n"
                        + '"' + python.replace("%","%%") + '" -I -c "' + boot + '" "%~dp0install.json" ' + mode + "%*\r\n")
                (path / file).write_bytes(code.encode("ascii"))
            marker.write_text(json.dumps(dict(root=str(ROOT), added=current.get("added", False) or raw != new)),
                              encoding="utf-8")
        if new != raw:
            winreg.SetValueEx(reg, "Path", 0, kind, new)
            broadcast()
    if remove:
        for file in FILES:
            (path / file).unlink(missing_ok=True)
        marker.unlink()
        print("Removed py-cuff launchers. Environments and snapshots were kept.")
    else:
        print(f"py-cuff installed in {path}")
        print("Open a new terminal and run py-cuff, py-cuff gui, or py-cuff tui.")


if __name__ == "__main__":
    configure("--uninstall" in sys.argv)
