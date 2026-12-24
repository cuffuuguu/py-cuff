"""Build a per-user x64 installer. Run with Python 3.9+ on Windows."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile

from dependencies import BUILD, ROOT, fetch, dependencies

sys.path.insert(0, str(ROOT))
from version import VERSION

WINDOWS = ROOT / "windows"
DIST = ROOT / "dist"
SETUP = "py-cuff-setup-x64.exe"
MODULES = """
cleanup compatibility diagnostics discovery gpu install inventory language launcher
operations project_context purge py_cuff records research runtime_upgrade shared_env
storage tui updates version workspace self_update interpreters project_sync sandbox changes
""".split()
WEB = "app.js art.svg index.html lab.js logo.svg style.css".split()


def compiler():
    archive = fetch("nsis.tar.gz")
    directory = BUILD / "compiler"
    with tarfile.open(archive) as source:
        for m in source:
            relative = Path(m.name)
            if relative.parts[:2] != ("nsis-bundle", "windows") or m.isdir():
                continue
            if not m.isfile() or ".." in relative.parts:
                raise ValueError(m.name)
            path = directory.joinpath(*relative.parts[2:])
            path.parent.mkdir(parents=True, exist_ok=True)
            with source.extractfile(m) as src, path.open("wb") as dst:
                shutil.copyfileobj(src, dst)
    return directory / "makensis.exe"


def launcher(stage):
    csc = Path(os.environ["SystemRoot"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    (stage / "release.cs").write_text('class Release { public const string Version = "' + VERSION + '.0"; }')
    cmd = [str(csc), "/nologo", "/optimize+", "/platform:x64", "/debug-"]
    subprocess.run(cmd + ["/out:Icon.exe", "/reference:System.Drawing.dll", str(WINDOWS / "Icon.cs")],
                   cwd=stage, check=True)
    subprocess.run([str(stage / "Icon.exe")], cwd=stage, check=True)
    for mode, file in [("exe","py-cuff"), ("winexe","py-cuff-gui")]:
        subprocess.run(cmd + ["/target:" + mode, "/out:payload\\bin\\" + file + ".exe",
                              "/win32icon:app.ico", "/reference:System.Windows.Forms.dll",
                              "release.cs", str(WINDOWS / "Launcher.cs")], cwd=stage, check=True)
    shutil.copyfile(stage / "payload/bin/py-cuff.exe", stage / "payload/bin/py-cuff-tui.exe")
    subprocess.run(cmd + ["/target:winexe", "/out:payload\\app\\UpdateHost.exe",
                          "/reference:System.Windows.Forms.dll", str(WINDOWS / "UpdateHost.cs")],
                   cwd=stage, check=True)


def prepare(stage):
    payload = stage / "payload"
    app = payload / "app"
    (app / "web").mkdir(parents=True)
    (payload / "bin").mkdir()
    for name in [*(n+".py" for n in MODULES), "english.txt", *("web/"+s for s in WEB)]:
        shutil.copyfile(ROOT / name, app / name)
    for name in ["entry.py","register.py"]:
        shutil.copyfile(WINDOWS / name, app / name)
    for name in ("README.md","README.en.md","RESEARCH.md"):
        shutil.copyfile(ROOT / name, payload / name)
    (payload / "windows").mkdir()
    shutil.copyfile(WINDOWS / "README.md", payload / "windows/README.md")
    dependencies(payload / "runtime")
    launcher(stage)
    manifest = app / "managed-files.txt"
    manifest.touch()
    manifest.write_text("\n".join(str(p.relative_to(payload)) for p in sorted(payload.rglob("*"))
                                  if p.is_file()), encoding="utf-8")
    paths = sorted(payload.rglob("*"))
    instructions = []
    for path in reversed(paths):
        rel = str(path.relative_to(payload))
        if '"' in rel or "$" in rel or path.is_symlink():
            raise ValueError(rel)
        instructions.append(('RMDir' if path.is_dir() else 'Delete') + ' "$INSTDIR\\' + rel + '"')
    (stage / "installed-files.nsh").write_text("\n".join(instructions), encoding="utf-8-sig")
    shutil.copyfile(WINDOWS / "setup.nsi", stage / "setup.nsi")


def main():
    if os.name != "nt":
        raise SystemExit("Windows x64 required")
    BUILD.mkdir(exist_ok=True)
    DIST.mkdir(exist_ok=True)
    makensis = compiler()
    stage = Path(tempfile.mkdtemp(prefix="py-cuff-build-")).resolve()
    print("Stage:", stage, flush=True)
    prepare(stage)
    subprocess.run([str(makensis), "/V2", "/DVERSION=" + VERSION, "setup.nsi"],
                   cwd=stage, env=dict(os.environ, NSISDIR=str(makensis.parent)), check=True)
    setup = DIST / SETUP
    shutil.copyfile(stage / SETUP, setup)
    digest = hashlib.sha256(setup.read_bytes()).hexdigest()
    (DIST / "SHA256SUMS.txt").write_bytes(f"{digest}  {SETUP}\n".encode("ascii"))
    print(SETUP, setup.stat().st_size, digest)


if __name__ == "__main__":
    main()
