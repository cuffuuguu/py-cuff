"""Side-by-side Windows and Linux Python, PyTorch and CUDA releases. No driver changes."""
import json
import platform
from layout import WINDOWS, VENV_PY, NVCC, UV as UV_COMMAND
import os
from pathlib import Path
import re
import shutil
import subprocess

from inventory import LOCAL, describe
from operations import tool_path

# Stable releases checked against python.org, PyPI and the official torch wheel index.
PYTHON = "3.15.3"
TORCH = "2.16.0"
CUDA = "13.5.1"
UV = "0.14.0"
BACKEND = "cu135"
TORCH_SHA256 = "f58e0d485c7a4ddf5cb1eabe36c6f08855e08a78edaf6eb28e16cc43c748164d"
PYPI = "https://pypi.org/simple"
BASE = LOCAL / "py-cuff"
NAME = f"ai-py{PYTHON}-torch{TORCH}-{BACKEND}-{CUDA}"
ENV = BASE / "envs" / NAME
ARCH = platform.machine().lower()
PY = (BASE / "python" / f"cpython-{PYTHON}-windows-x86_64-none" / "python.exe" if WINDOWS else
      BASE / "python" / f"cpython-{PYTHON}-linux-{ARCH}-gnu" / "bin/python3")
EXE = ENV / VENV_PY
TOOLS = BASE / "toolkits" / CUDA
KIT = TOOLS / "nvidia/cu13"
MANAGER = BASE / "tools" / ("uv-" + UV) / "bin" / UV_COMMAND
WHEEL_PLATFORM = "win_amd64" if WINDOWS else f"manylinux_2_28_{ARCH}"
if not WINDOWS:
    TORCH_SHA256 = {
        "x86_64": "0929f609feb2bec4af94d0dea165c85bb60a59c89e345df6376a131c9f6ee5eb",
        "aarch64": "3ec587ae570aa7d0c4270289b81dbde1c8e4a5c7422edb0c8171e337e96817d8",
    }.get(ARCH, "")
WHEEL = (f"https://download-r2.pytorch.org/whl/{BACKEND}/torch-{TORCH}%2B{BACKEND}"
         f"-cp315-cp315-{WHEEL_PLATFORM}.whl#sha256={TORCH_SHA256}") if TORCH_SHA256 else ""


def plan():
    return dict(python=PYTHON, torch=TORCH, backend=BACKEND, cuda=CUDA, name=NAME,
                path=str(ENV), executable=str(EXE), toolkit=str(KIT), wheel=WHEEL)


def run(argv, output, variables=None, cwd=None):
    env = dict(os.environ if variables is None else variables)
    for k in list(env):
        if k.upper().startswith(("UV_", "PIP_")) or k.upper() in ("VIRTUAL_ENV","PYTHONHOME","PYTHONPATH"):
            env.pop(k)
    env.update(PYTHONUTF8="1", UV_HTTP_TIMEOUT="300", UV_HTTP_RETRIES="4", UV_CONCURRENT_DOWNLOADS="4")
    with subprocess.Popen([str(x) for x in argv], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, shell=False, env=env, cwd=cwd or BASE,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                          encoding="utf-8", errors="replace") as proc:
        lines = []
        for line in proc.stdout:
            output(line)
            lines.append(line)
        if proc.wait():
            raise ValueError("Command failed: " + "".join(lines)[-900:])
    return "".join(lines)


def provision(output, tools):
    if not WHEEL or (WINDOWS and os.environ.get("PROCESSOR_ARCHITECTURE", "").upper() != "AMD64"):
        raise ValueError("GPU installation requires Windows x64 or Linux x86_64/aarch64.")
    if not WINDOWS and platform.libc_ver()[0] != "glibc":
        raise ValueError("The pinned PyTorch GPU wheel requires glibc.")
    BASE.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(BASE).free < 12 * 1024**3:
        raise ValueError("At least 12 GiB of free disk space is required for installation.")
    install = ["pip","install","--no-config","--only-binary",":all:","--default-index",PYPI,
               "--link-mode","hardlink","--no-progress"]
    if not MANAGER.exists():
        uv = tool_path("uv", tools)
        if not uv:
            raise ValueError("請先在「路徑管理」設定 uv。")
        run([uv, *install, "--target", MANAGER.parent.parent, "uv==" + UV], output)
    if not PY.is_file():
        run([MANAGER, "python", "install", "--no-bin", *(["--no-registry"] if WINDOWS else []), "--no-config",
             "--install-dir", BASE / "python", PYTHON], output)
    if not ENV.exists():
        run([MANAGER, "venv", "--offline", "--no-config", "--no-project", "--python", PY, ENV], output)
    info = describe(ENV)
    if (not info or info["issue"] or info["kind"] != "venv" or info["version"] != PYTHON
            or ENV.resolve() != ENV):
        raise ValueError("Unexpected environment at " + str(ENV))
    output("\n[1/2] PyTorch " + TORCH + " + " + BACKEND + "\n")
    run([MANAGER, *install, "--python", EXE, WHEEL, "pip", "numpy"], output)
    check_torch(output)
    # Torch pins a specific CUDA runtime. The compiler and SDK must be independently versioned.
    output("\n[2/2] CUDA Toolkit " + CUDA + "\n")
    run([MANAGER, *install, "--python", EXE, "--target", TOOLS, "cuda-toolkit[all]==" + CUDA], output)


PROBE = """
import importlib.metadata as meta, json, platform
import numpy, torch
if not torch.cuda.is_available():
    raise RuntimeError('CUDA device not available')
x = torch.arange(256, device='cuda', dtype=torch.float32).reshape(16,16).requires_grad_()
score = (x @ torch.eye(16, device='cuda')).sum()
score.backward()
out = torch.nn.functional.conv2d(torch.ones((1,1,8,8), device='cuda'), torch.ones((1,1,3,3), device='cuda'))
torch.cuda.synchronize()
if score.item() != 32640 or not (x.grad == 1).all().item() or not (out == 9).all().item():
    raise RuntimeError('Unexpected result on GPU')
print(json.dumps(dict(python=platform.python_version(), torch=torch.__version__, numpy=numpy.__version__,
    runtime=meta.version('cuda-toolkit'), cuda=torch.version.cuda,
    gpu=torch.cuda.get_device_name(0), capability=torch.cuda.get_device_capability(0),
    cudnn=torch.backends.cudnn.version(), matmul=score.item(), backward=True, convolution=True)))
"""


def check_torch(output):
    from gpu import session_env
    info = describe(ENV)
    if not info or info["issue"]:
        raise ValueError("Run py-cuff upgrade --apply first.")
    run([MANAGER, "pip", "check", "--python", EXE, "--no-config"], output)
    text = run([EXE, "-I", "-B", "-c", PROBE], output, session_env(info, ""))
    result = json.loads(text.strip().splitlines()[-1])
    if (result["python"] != PYTHON or result["torch"] != TORCH+"+"+BACKEND
            or result["cuda"] != ".".join(CUDA.split(".")[:2])):
        raise ValueError("Unexpected Python or PyTorch version.")
    return result


def verify(output):
    result = check_torch(output)
    if not (TOOLS / f"cuda_toolkit-{CUDA}.dist-info/METADATA").is_file() or not (KIT / "include/cuda_runtime.h").is_file():
        raise ValueError("Incomplete NVIDIA Toolkit. Run py-cuff upgrade --apply.")
    nvcc = run([KIT / "bin" / NVCC, "--version"], output)
    match = re.search(r"release ([\d.]+), V([\d.]+)", nvcc)
    if not match or not CUDA.startswith(match[1]+"."):
        raise ValueError("CUDA Toolkit version mismatch.")
    result.update(nvcc=match[2], toolkit=CUDA, path=str(ENV), toolkitPath=str(KIT))
    return result


def upgrade(ws, output, make_default=False):
    from discovery import load, save
    from inventory import protected_source
    from records import snapshot
    existing = describe(ENV)
    if existing and protected_source(existing, ws.options, ws.known):
        output("Verifying the protected GPU environment without reinstalling packages.\n")
    else:
        provision(output, ws.options.get("tools", {}))
    result = verify(output)
    with ws.lock:
        ws.known.update((str(PY.parent), str(ENV)))
        ws.refresh()
        env = next(e for e in ws.data["envs"] if Path(e["path"]) == ENV)
        ws.options.update(load("options.json", {}))
        snapshot(env, ENV, str(KIT), "GPU 驗證通過")
        options = dict(ws.options, aiRuntime=dict(id=env["id"], **result))
        if make_default:
            options["shared"] = env["id"]
            options.pop("sharedSettings", None)
        save("options.json", options)
        ws.options = options
        ws.revision += 1
    return result
