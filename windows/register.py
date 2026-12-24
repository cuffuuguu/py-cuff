"""Maintain the user PATH without truncating it or expanding existing %variables%."""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import winreg

APP = Path(__file__).resolve().parent
sys.path.insert(0, str(APP))
from install import broadcast, edit_path


def import_checkout_state(root):
    """Import only JSON from an existing source launcher, never replace installed state."""
    marker = root / "bin/install.json"
    state = Path(os.environ["LOCALAPPDATA"]) / "py-cuff/state"
    if state.exists() or not marker.is_file():
        return
    old = Path(json.loads(marker.read_text(encoding="utf-8"))["root"])
    if not old.is_absolute() or str(old).startswith("\\\\") or not (old / "launcher.py").is_file():
        return
    source = old / (".pydeck" if (old / ".pydeck/options.json").is_file() else ".py-cuff")
    if not source.is_dir():
        return
    state.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=state.parent) as tmp:
        staged = Path(tmp) / "state"
        staged.mkdir()
        for file in source.glob("*.json"):
            if file.is_file() and file.resolve().parent == source.resolve():
                shutil.copyfile(file, staged / file.name)
        staged.rename(state)


def register(remove, hive=winreg.HKEY_CURRENT_USER, subkey="Environment"):
    root = APP.parent
    folder = root / "bin"
    marker = root / "path-added"
    if ";" in str(folder):
        raise ValueError("The install path cannot contain semicolons.")
    with winreg.CreateKeyEx(hive, subkey, 0, winreg.KEY_QUERY_VALUE | winreg.KEY_SET_VALUE) as key:
        try:
            old, kind = winreg.QueryValueEx(key, "Path")
        except FileNotFoundError:
            old, kind = "", winreg.REG_EXPAND_SZ
        if kind not in (winreg.REG_SZ, winreg.REG_EXPAND_SZ):
            raise ValueError("Unexpected user PATH registry type.")
        if remove and not marker.is_file():
            return
        new = edit_path(old, folder, remove)
        if new != old:
            if not remove:
                marker.touch()
            winreg.SetValueEx(key, "Path", 0, kind, new)
        if remove:
            marker.unlink(missing_ok=True)
    if subkey == "Environment" and new != old:
        broadcast()


if __name__ == "__main__":
    if sys.argv[1] == "add":
        import_checkout_state(APP.parent)
    register(sys.argv[1] == "remove")
