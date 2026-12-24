"""Isolated Windows regression test for manual upgrade, one-click swap, and rollback."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

from dependencies import ROOT
sys.path.insert(0, str(ROOT))
from version import VERSION

SETUP = "py-cuff-setup-x64.exe"
OLD_SHA = "457bfb8af3ed0197da0aceab3d7ed414f364f1ec47222f25eb4bd01145aecf94"

# Run inside the test installation with network responses supplied by the local build.
OFFLINE = """
from pathlib import Path
import hashlib, json, sys, shutil
sys.path.insert(0, sys.argv[1])
import self_update as u
assert u.BUNDLED and u.VERSION == '0.1.99'
file = Path(sys.argv[2])
digest = hashlib.sha256(file.read_bytes()).hexdigest()
sums = (digest + '  ' + u.SETUP + '\\n').encode()
base = u.ORIGIN+'/releases/download/v0.2.0/'
release = dict(tag_name='v0.2.0', draft=False, prerelease=False, html_url=u.ORIGIN+'/releases/tag/v0.2.0', assets=[])
for name, size, sha in [(u.SETUP, file.stat().st_size, digest), (u.SUMS, len(sums), hashlib.sha256(sums).hexdigest())]:
    release['assets'].append(dict(name=name,size=size,digest='sha256:'+sha,state='uploaded',browser_download_url=base+name))
def fixture(url,limit,dst=None):
    if url == u.API:
        return json.dumps(release).encode()
    if url == base+u.SUMS:
        return sums
    assert url==base+u.SETUP and dst is not None
    shutil.copyfile(file,dst)
    return hashlib.sha256(dst.read_bytes()).hexdigest()
u._get=fixture
assert u.apply('0.2.0')['state']=='restarting'
""".replace("0.2.0", VERSION)


def rollback(parent, helper, env):
    """Fail partway through a swap, and check the previous files are back."""
    home = parent / "rollback"
    stage = home / ".update-test"
    parts = ("bin/py-cuff.exe","bin/py-cuff-gui.exe","bin/py-cuff-tui.exe","app/entry.py",
             "runtime/a","README.md","README.en.md","RESEARCH.md","windows/README.md","Uninstall.exe")
    for rel in parts:
        for folder, value in [(home, b"old"), (stage/"py-cuff-portable", b"new")]:
            if rel == "windows/README.md" and value == b"new":
                continue
            f = folder / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(value)
    (stage/"py-cuff-portable/portable.flag").touch()
    runner = stage/"UpdateHost.exe"
    shutil.copyfile(helper, runner)
    process = subprocess.run([str(runner),"2147483647",VERSION,"0"], cwd=stage,env=env, timeout=40)
    assert process.returncode==1 and (home/"update-result.txt").read_text(encoding="utf-8").startswith("ERROR")
    assert all((home/p).read_bytes() == b"old" for p in parts)


def smoke(old):
    assert hashlib.sha256(old.read_bytes()).hexdigest()==OLD_SHA
    new = ROOT / "dist" / SETUP
    assert hashlib.sha256(new.read_bytes()).hexdigest()==(ROOT/"dist/SHA256SUMS.txt").read_text().split()[0]
    with tempfile.TemporaryDirectory(prefix="py-cuff-update-test-") as tmp:
        tmp = Path(tmp).resolve()
        work = tmp/"中文 test"
        work.mkdir()
        env = dict(os.environ, LOCALAPPDATA=str(tmp/"Local"), APPDATA=str(tmp/"Roaming"),
                   USERPROFILE=str(tmp), UV_CACHE_DIR=str(tmp/"cache"))
        state = tmp/"Local/py-cuff/state"
        state.mkdir(parents=True)
        home = work/"py-cuff-portable"
        exe = home/"bin/py-cuff.exe"
        assert home.is_relative_to(tmp)
        def install(source):
            setup = work/SETUP
            shutil.copyfile(source,setup)
            subprocess.run([str(setup),"/S","/PORTABLE"],cwd=work,env=env,check=True,timeout=280)
            assert (home/"portable.flag").exists()
        def run(*args):
            return subprocess.check_output([str(exe),*args],cwd=work,env=env,encoding="utf-8",timeout=90)
        install(old)
        assert run("--version").strip()=="py-cuff 0.1.0"
        print("Installed previous public release", flush=True)
        (state/"options.json").write_text(json.dumps(dict(full=True, lang="en", profiles=[], tools={}, pins=[])))
        (state/"update-settings.json").write_text('{"auto":false}')
        (work/".git").mkdir()
        python = Path(json.loads(run("--json"))["python"])
        assert python.is_relative_to(state) and python.is_file()
        for name, data in {"records.json":[{"key":"history"}], "record-history.json":{"name":"研究","packages":[]},
                           "purge-history.json":{"removed":[]}}.items():
            (state/name).write_text(json.dumps(data),encoding="utf-8")
        snapshots = {p:p.read_bytes() for p in state.glob("*.json")}
        assert json.loads(snapshots[state/"options.json"])["profiles"]
        install(new)
        assert run("--version").strip()=="py-cuff "+VERSION
        assert all(p.read_bytes()==data for p,data in snapshots.items())
        print("Manual upgrade preserved user state",flush=True)
        rollback(tmp,home/"app/UpdateHost.exe",env)
        print("Rollback restored the old installation after a failed swap",flush=True)
        (home/"app/version.py").write_text('VERSION = "0.1.99"\n')
        assert run("--version").strip()=="py-cuff 0.1.99"
        subprocess.run([str(home/"runtime/python/python.exe"),"-I","-B","-c",OFFLINE,str(home/"app"),str(new)],
                       cwd=work,env=env,check=True,timeout=360)
        status = home/"update-result.txt"
        for _ in range(240):
            if status.is_file() and status.stat().st_size:
                break
            time.sleep(.5)
        assert status.read_text(encoding="utf-8")=="OK "+VERSION, status.read_text(encoding="utf-8")
        assert run("--version").strip()=="py-cuff "+VERSION
        assert all(p.read_bytes()==data for p,data in snapshots.items())
        assert Path(json.loads(run("--json"))["python"])==python
        assert run("run","-c","print(123)").strip()=="123"
        print("Self-update kept settings, project link, interpreter, index and snapshot bytes intact",flush=True)
        for _ in range(240):
            if not list(home.glob(".update-*/previous/runtime/python/python.exe")):
                break
            time.sleep(.5)
        time.sleep(2)
        subprocess.run([str(home/"Uninstall.exe"),"/S"],cwd=work,env=env,timeout=180,check=True)
        for _ in range(240):
            if not (home/"Uninstall.exe").exists():
                break
            time.sleep(.5)
        assert not exe.exists() and all(p.read_bytes()==data for p,data in snapshots.items())


if __name__ == "__main__":
    smoke(Path(sys.argv[1]).resolve(strict=True))
