# Building py-cuff for Windows

Build on Windows x64 with Python 3.9+, the Windows curl client and the .NET Framework 4.x compiler. Run these commands from the repository root.

```powershell
python -E -s windows/build.py
python -E -s windows/smoke.py
```

The first build downloads the pinned archives in [dependencies.py](dependencies.py). Each SHA-256 is checked before extraction. Inputs come from [python-build-standalone](https://github.com/astral-sh/python-build-standalone/releases/tag/20261215), the [electron-builder NSIS toolset](https://github.com/electron-userland/electron-builder-binaries/releases/tag/nsis%402.0.4) and the uv, packaging and Send2Trash wheels on PyPI. The Python distribution and wheels retain their license files.

The build copies an explicit list of app modules, web assets and documentation into a new staging directory under the Windows temp folder. Its location is printed for inspection. The CLI and GUI launchers run a private Python interpreter in isolated mode. The installer's only PATH entry is its launcher directory. The app's Python and uv stay out of the system search path.

The smoke test runs the installer with `/S /PORTABLE` in a temporary directory. It uses a disposable registry key to test the same PATH code without editing the current user's environment. It checks a starter venv, argument forwarding, both terminal entry points, the GUI resources and uninstallation. The test removes its own temporary directory on exit.

For the v0.2.0 update test, save the published v0.1.0 installer separately. Run `python -E -s windows/update_smoke.py <path-to-v0.1.0-installer>`. It checks the old installer digest, upgrades a portable copy, exercises a failed file swap and simulates a newer GitHub release using the local installer. The test compares the state files byte for byte and runs Python from the original starter environment after the update.

The updater accepts stable tags from the official public repository. Keep the asset names below and provide a single SHA-256 entry for the installer. The Windows helper replaces the program files after the running instance exits. It never launches the uninstaller or rebuilds project environments. A successful version check lets it discard files identified in the previous build manifest.

## Release checklist

1. Update [version.py](../version.py). Run `python -E -s -m unittest -q` and both commands above.
2. Keep the staged runtime free of local projects, indices, snapshots and developer-specific paths. Check the installed commands with Python absent from PATH.
3. Publish `dist/py-cuff-setup-x64.exe` and `dist/SHA256SUMS.txt` together. Keep these names stable so that the download links in both READMEs continue to work. If the executable is signed after compilation, regenerate the checksum first.
4. Download both published files and compare `Get-FileHash -Algorithm SHA256` with the release checksum. Do not upload the build directory.
