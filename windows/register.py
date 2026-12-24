"""Maintain the user PATH without truncating it or expanding existing %variables%."""
from pathlib import Path
import sys
import winreg

APP = Path(__file__).resolve().parent
sys.path.insert(0, str(APP))
from install import broadcast, edit_path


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
    register(sys.argv[1] == "remove")
