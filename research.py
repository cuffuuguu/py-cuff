"""Non-executing Python and accelerator inventory for consolidation and snapshots."""
from pathlib import Path
import re

from inventory import norm, packages


def ai_package(name):
    return norm(name).startswith(("torch", "pytorch", "nvidia-", "cuda", "cudnn", "cupy",
                                  "tensorflow", "xformers", "jax", "onnx", "triton", "tensorrt",
                                  "transformers", "bitsandbytes", "diffusers", "scipy", "numpy",
                                  "pandas", "scikit-", "opencv-", "accelerate", "safetensors"))


def runtime(env, rows=None):
    items = {norm(p["name"]): p["version"] for p in (packages(env) if rows is None else rows)}
    torch = items.get("torch") or items.get("pytorch", "")
    backend = ""
    if torch:
        suffix = re.search(r"\+(cu\d+|cpu|rocm[\d.]+)", torch)
        backend = suffix[1] if suffix else "?"
        path = Path(env["path"]) / "Lib/site-packages/torch/version.py"
        try:
            with path.open(encoding="utf-8", errors="replace") as f:
                text = f.read(16384)
            match = re.search(r"""(?m)^cuda(?:\s*:[^=\n]+)?\s*=\s*['"](\d+)\.(\d+)""", text)
            if match:
                backend = "cu" + match[1] + match[2]
            elif backend == "?" and re.search(r"(?m)^cuda[^=\n]*=\s*None\b", text):
                backend = "cpu" if not re.search(r"""(?m)^hip[^=\n]*=\s*['"]""", text) else "rocm"
        except OSError:
            pass
    return dict(torch=torch, backend=backend, python=env["version"],
                cuda=items.get("pytorch-cuda") or items.get("cudatoolkit") or items.get("cuda-runtime", ""),
                ai=[k for k in sorted(items) if ai_package(k)])


def lock_status(folder):
    folder = Path(folder)
    manifest = folder / "pyproject.toml"
    for filename in ("uv.lock", "poetry.lock", "pdm.lock"):
        lock = folder / filename
        if lock.is_file():
            try:
                return filename + (" · 舊於專案宣告" if manifest.stat().st_mtime_ns > lock.stat().st_mtime_ns else "")
            except OSError:
                return filename
    return ""


def inspect(ws):
    result = []
    for e in ws.data["envs"]:
        item = runtime(e)
        item.update(id=e["id"], lock=lock_status(e["project"]))
        result.append(item)
    return result


def reuse_options(ws, ident):
    """A shortlist, never permission to silently relink or remove the source."""
    from compatibility import check
    src = ws.environment(ident)
    old = packages(src)
    info = runtime(src, old)
    options = []
    if src["kind"] != "venv" or not old:
        return options
    def versions(rows):
        return {norm(p["name"]):p["version"] for p in rows
                if norm(p["name"]) not in {"pip", "setuptools", "wheel"}}
    required = versions(old)
    if not required:
        return options
    for e in ws.data["envs"]:
        if e["id"] == ident or e["kind"] != "venv" or e["issue"]:
            continue
        rows = packages(e)
        if transition(info, runtime(e, rows)):
            continue
        have = versions(rows)
        if any(have.get(k) != v for k, v in required.items()):
            continue
        if any(any((Path(x["path"]) / "Lib/site-packages").glob("*.dist-info/direct_url.json"))
               for x in [src, e]):
            continue
        try:
            check(src["project"], e)
        except (OSError, ValueError):
            continue
        options.append(dict(id=e["id"], extra=len(have) - len(required), match=len(required)))
    return sorted(options, key=lambda x:x["extra"])


def calculate_diff(old, new):
    def index(rows):
        return {norm(p["name"]): p["version"]+" ["+p["source"]+"]" for p in rows}
    a, b = index(old), index(new)
    return [dict(name=k, before=a.get(k, ""), after=b.get(k, ""),
                 kind="added" if k not in a else "removed" if k not in b else "changed",
                 ai=ai_package(k)) for k in sorted(a.keys() | b.keys(), key=lambda k:(not ai_package(k), k))
            if a.get(k) != b.get(k)]


def transition(old, new):
    """Differences that call for explicit review even with loose requirements."""
    warnings = []
    if old["python"].split(".")[:2] != new["python"].split(".")[:2]:
        warnings.append(f'Python {old["python"]} → {new["python"]}')
    if old["torch"] and (old["backend"] != new["backend"] or old["backend"] == "?"):
        warnings.append('PyTorch ' + old["backend"] + " → " + (new["backend"] or "—"))
    return warnings


def compare(ws, data):
    from records import record
    if data.get("key"):
        source = record(data["key"])
        old_rows = source["packages"]
        old = source.get("runtime") or runtime_from_record(source)
    else:
        source = ws.environment(data["id"])
        old_rows = packages(source)
        old = runtime(source, old_rows)
    target = ws.environment(data["target"])
    new_rows = packages(target)
    new = runtime(target, new_rows)
    return dict(old=old, new=new, changes=calculate_diff(old_rows, new_rows),
                warnings=transition(old, new))


def runtime_from_record(snapshot):
    # Never read current files to reconstruct historical build metadata.
    items = {norm(p["name"]):p["version"] for p in snapshot["packages"]}
    torch = items.get("torch") or items.get("pytorch", "")
    tag = re.search(r"\+(cu\d+|cpu|rocm[\d.]+)", torch)
    return dict(python=snapshot["version"], torch=torch, backend=tag[1] if tag else "?" if torch else "")
