"""Verify the actual setup executable without touching the user's installed copy or PATH."""
from pathlib import Path
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen

from dependencies import ROOT

REGISTRY_TEST = """
import importlib.util, pathlib, uuid, winreg, sys
spec=importlib.util.spec_from_file_location("registration", sys.argv[1])
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
hive=winreg.HKEY_CURRENT_USER
k="Software\\\\py-cuff-smoke-"+uuid.uuid4().hex
original="%SystemRoot%;test"
try:
    with winreg.CreateKey(hive,k) as key:
        winreg.SetValueEx(key, "Path",0,winreg.REG_EXPAND_SZ,original)
        for i in range(2):
            m.register(False,hive,k)
        assert winreg.QueryValueEx(key,"Path")== (original+";"+str(m.APP.parent / "bin"),winreg.REG_EXPAND_SZ)
        m.register(True,hive,k)
        assert winreg.QueryValueEx(key,"Path")== (original,winreg.REG_EXPAND_SZ)
finally:
    winreg.DeleteKey(hive,k)
"""


def verify():
    dist = ROOT / "dist"
    src = dist / "py-cuff-setup-x64.exe"
    assert hashlib.sha256(src.read_bytes()).hexdigest() == (dist/"SHA256SUMS.txt").read_text().split()[0]
    with tempfile.TemporaryDirectory(prefix="py-cuff-install-") as tmp:
        sandbox = Path(tmp).resolve()
        test = sandbox / "中文 path"
        test.mkdir()
        setup = test / src.name
        shutil.copyfile(src, setup)
        home = test / "py-cuff-portable"
        assert home.resolve().is_relative_to(sandbox) and not home.exists()
        env = dict(os.environ, LOCALAPPDATA=str(sandbox/"local"), APPDATA=str(sandbox/"roaming"),
                   UV_CACHE_DIR=str(sandbox/"cache"), USERPROFILE=str(sandbox),
                   PATH=os.pathsep.join([str(home/"bin"), os.environ["SystemRoot"]+"\\System32",os.environ["SystemRoot"]]))
        for k in ("PYTHONPATH","PYTHONHOME","VIRTUAL_ENV","CONDA_PREFIX","CONDA_EXE"):
            env.pop(k,None)
        project = test / "project"
        (project/".git").mkdir(parents=True)
        def invoke(*args, data=""):
            return subprocess.check_output(list(map(str,args)),cwd=project,env=env,input=data,
                                           encoding="utf-8",timeout=180)
        print("Installing into an isolated directory", flush=True)
        invoke(setup,"/S","/PORTABLE")
        assert (home / "portable.flag").is_file()
        exe = home / "bin/py-cuff.exe"
        python = home / "runtime/python/python.exe"
        invoke(python,"-I","-B","-c",REGISTRY_TEST,home/"app/register.py")
        print("PATH add, duplicate install and PATH removal passed", flush=True)
        state = sandbox/"local/py-cuff/state"
        state.mkdir(parents=True,exist_ok=True)
        (state/"options.json").write_text(json.dumps(dict(full=True, lang="en", profiles=[], tools={}, pins=[])))
        (state/"update-settings.json").write_text('{"auto":false}')
        assert invoke(exe,"--version").strip() == "py-cuff "+(ROOT/"version.py").read_text().split('"')[1]
        resolved = Path(invoke(exe).strip())
        assert resolved.is_file() and resolved == project / ".venv/Scripts/python.exe"
        before = json.loads(invoke(exe,"diff","--json"))
        assert before["active"]
        point = json.loads(invoke(exe,"--json"))["checkpoint"]
        assert point["state"] == "reused" and point["automatic"] and point["session"] == before["session"]
        arg = 'a path with "quotes" and a trailing backslash\\'
        assert json.loads(invoke(exe,"run","-c","import sys,json;print(json.dumps(sys.argv[1:]))",arg,"")) == [arg,""]
        assert "Workspace" in invoke(exe,"tui",data="q\n")
        assert "Workspace" in invoke(home/"bin/py-cuff-tui.exe",data="q\n")
        assert json.loads(invoke(exe,"doctor","--json"))["project"]["python"]==str(resolved)
        assert isinstance(json.loads(invoke(exe,"python","list","--json")), list)
        assert json.loads(invoke(exe,"updates","--cached","--json"))["auto"] is False
        assert json.loads(invoke(exe,"upgrade","--json"))["backend"].startswith("cu")
        print("CLI, TUI, starter venv, Unicode and argument quoting passed",flush=True)
        with subprocess.Popen([str(exe),"gui","--no-browser"],env=env,cwd=project,stdout=subprocess.PIPE,
                              encoding="utf-8", creationflags=subprocess.CREATE_NEW_PROCESS_GROUP) as proc:
            try:
                line = proc.stdout.readline()
                print(line.strip(),flush=True)
                url = line.split()[1]
                assert url.startswith("http://127.0.0.1:")
                for name in ("", "style.css", "app.js", "lab.js", "logo.svg", "art.svg"):
                    assert len(urlopen(url+name,timeout=10).read())>100
            finally:
                # The launcher can exit as soon as taskkill stops its child,
                # causing taskkill to report a missing parent despite success.
                if proc.poll() is None:
                    subprocess.run(["taskkill.exe","/PID",str(proc.pid),"/T","/F"],
                                   stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=15)
                proc.wait(15)
        print("Local GUI served every resource", flush=True)
        keep = home / "user-file.txt"
        keep.write_text("keep")
        assert (home / "portable.flag").is_file()
        invoke(home/"Uninstall.exe","/S")
        for _ in range(240):
            if not (home/"Uninstall.exe").exists():
                break
            time.sleep(.5)
        assert not exe.exists() and not python.exists() and not (home/"app/entry.py").exists()
        assert keep.read_text()=="keep" and (state/"options.json").exists()
        print("Uninstall preserved settings and unrelated files", flush=True)


if __name__=="__main__":
    verify()
