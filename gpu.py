"""Read driver, toolkit and package metadata independently."""
import csv
import os
from pathlib import Path
import re
import shutil
import subprocess

from discovery import key
from inventory import children, packages

SYSTEM = Path(os.environ.get("SystemRoot", "C:/Windows")) / "System32"
PROGRAMS = Path(os.environ.get("ProgramFiles", "C:/Program Files"))


def toolkits():
    roots = children(PROGRAMS / "NVIDIA GPU Computing Toolkit/CUDA")
    roots += [Path(v) for k, v in os.environ.items() if k.startswith("CUDA_PATH") or k == "CUDA_HOME"]
    roots += [Path(p).parent for p in os.get_exec_path() if os.path.isfile(Path(p) / "nvcc.exe")]
    active = shutil.which("nvcc.exe")
    seen = {}
    for p in roots:
        nvcc = p / "bin/nvcc.exe"
        if p.is_absolute() and os.path.isdir(p):
            seen[key(p)] = dict(name=p.name, path=str(p), compiler=nvcc.is_file(),
                                active=bool(active and key(nvcc) == key(active)),
                                default=key(p) == key(os.environ.get("CUDA_PATH") or "."))
    return list(seen.values())


def report(envs):
    result = dict(gpus=[], kits=toolkits(), driverCuda="", libraries=[],
                  variables={k:v for k,v in os.environ.items() if k.startswith("CUDA_PATH") or
                             k in ("CUDA_HOME", "CUDA_VISIBLE_DEVICES")})
    for exe in (SYSTEM / "nvidia-smi.exe", PROGRAMS / "NVIDIA Corporation/NVSMI/nvidia-smi.exe"):
        if not exe.is_file():
            continue
        def smi(*args):
            return subprocess.check_output([str(exe), *args], stderr=subprocess.DEVNULL,
                                           timeout=6, creationflags=subprocess.CREATE_NO_WINDOW,
                                           text=True, encoding="utf-8", errors="replace")
        try:
            data = smi("--query-gpu=name,driver_version,memory.total,memory.used,utilization.gpu,temperature.gpu",
                       "--format=csv,noheader,nounits")
            result["gpus"] = list(csv.reader(data.splitlines(), skipinitialspace=True))
            match = re.search(r"CUDA (?:UMD )?Version:\s*([\d.]+)", smi())
            if match:
                result["driverCuda"] = match.group(1)
            break
        except (OSError, subprocess.SubprocessError):
            continue
    for e in envs:
        libs = [p for p in packages(e) if p["name"].lower().startswith(
            ("cuda", "cudnn", "nvidia-", "cupy", "onnxruntime-gpu", "pytorch", "tensorflow", "tensorrt"))
            or p["name"] in ("torch", "jaxlib", "triton")]
        if libs:
            version = ""
            try:
                info = Path(e["path"]) / "Lib/site-packages/torch/version.py"
                match = re.search(r"""(?m)^cuda(?:\s*:[^=]+)?\s*=\s*['"]([\d.]+)['"]""",
                                  info.read_text(encoding="utf-8"))
                if match:
                    version = match.group(1)
            except OSError:
                pass
            result["libraries"].append(dict(id=e["id"], libs=libs, torchCuda=version))
    return result


def terminal(env, toolkit, project=None):
    variables = os.environ.copy()
    folders = []
    if toolkit:
        kit = next(k for k in toolkits() if k["path"] == toolkit and k["compiler"])
        variables.update(CUDA_PATH=kit["path"], CUDA_HOME=kit["path"])
        folders.append(str(Path(kit["path"]) / "bin"))
        folders.append(str(Path(kit["path"]) / "libnvvp"))
    if env:
        if env["issue"]:
            raise ValueError(env["issue"])
        root = Path(env["path"])
        folders.extend(str(root / folder) for folder in ("Scripts", "", "Library/bin", "Library/usr/bin"))
        for k in ("VIRTUAL_ENV", "CONDA_PREFIX", "CONDA_DEFAULT_ENV", "PYTHONHOME", "PYTHONPATH"):
            variables.pop(k, None)
        if env["kind"] == "venv":
            variables["VIRTUAL_ENV"] = str(root)
        if env["kind"] == "conda":
            variables.update(CONDA_PREFIX=str(root), CONDA_DEFAULT_ENV=env["name"])
    variables["PATH"] = os.pathsep.join(folders + [variables.get("PATH", "")])
    subprocess.Popen([str(SYSTEM / "cmd.exe"), "/D", "/K", "echo PyDeck ^| Python and CUDA paths are set for this window."],
                     creationflags=subprocess.CREATE_NEW_CONSOLE, env=variables,
                     cwd=project or (env["project"] if env else Path.home()))
