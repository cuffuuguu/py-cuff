"""Pinned Windows x64 build inputs. Never copy an installed Python or user site."""
import hashlib
import subprocess
from pathlib import Path
import tarfile
from zipfile import ZipFile
import shutil

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
INPUTS = {
    "nsis.tar.gz": (
        "https://github.com/electron-userland/electron-builder-binaries/releases/download/nsis%402.0.4/nsis-bundle-3.13.tar.gz",
        "c18e9ad9684cf4c5bbd7b768cbf1b056d40771d7bd9ae1b513346452decf89d2"),
    "python.tar.gz": (
        "https://github.com/astral-sh/python-build-standalone/releases/download/20261215/"
        "cpython-3.14.11%2B20261215-x86_64-pc-windows-msvc-install_only_stripped.tar.gz",
        "2f672c11688b2da2978d8cdad544ae6b8260e015a913f0890b57855da0d7a69d"),
    "uv.whl": (
        "https://files.pythonhosted.org/packages/bf/58/06a44d31faa6c149eb8ff52b5f8788a1a7ab49a99600d648c49c96d0f53d/uv-0.14.0-py3-none-win_amd64.whl",
        "bf2aa77b0798ddc74520593c4a89f37deca603761eec08a792587a934f42ecb3"),
    "packaging.whl": (
        "https://files.pythonhosted.org/packages/ba/7b/5504f91c9c2733f693d7759e50ede5d27119d4da7e5836c46d3b5ff81d56/packaging-26.4-py3-none-any.whl",
        "81383611a09c1bc0b08b76e0fd5829d7c6824c65b27a6aee339da133f4233ea2"),
    "send2trash.whl": (
        "https://files.pythonhosted.org/packages/b2/de/7a9e77bd4c5f6eb11d90eb75807c1e1f0ea54997b05ae86d6fc5fa080c04/send2trash-2.2.0-py3-none-any.whl",
        "7f540296d59744fbf2f88b0d6f3a484af78c94d3c20e0875a4d5eed61aef037c"),
}


def fetch(name):
    url, sha = INPUTS[name]
    path = BUILD / "downloads" / name
    path.parent.mkdir(exist_ok=True, parents=True)
    if not path.exists():
        print("Downloading", name, flush=True)
        subprocess.run(["curl.exe", "--fail", "--silent", "--show-error", "--location",
                        "--proto", "=https", "--retry", "2", "--max-time", "180",
                        "--output", str(path.with_suffix(".part")), url], check=True)
        path.with_suffix(".part").replace(path)
    if hashlib.sha256(path.read_bytes()).hexdigest() != sha:
        raise ValueError(f"Checksum mismatch: {name}")
    return path


def dependencies(staging):
    with tarfile.open(fetch("python.tar.gz")) as archive:
        for member in archive:
            if member.isdir():
                continue
            target = staging / member.name
            if not member.isfile() or not target.absolute().is_relative_to(staging / "python") or ".." in target.parts:
                raise ValueError(member.name)
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.extractfile(member) as src, target.open("wb") as dst:
                shutil.copyfileobj(src, dst)
    for name in ("packaging.whl", "send2trash.whl"):
        with ZipFile(fetch(name)) as wheel:
            wheel.extractall(staging / "python/Lib/site-packages")
    with ZipFile(fetch("uv.whl")) as wheel:
        for item in wheel.namelist():
            if item.endswith("/scripts/uv.exe"):
                (staging / "uv.exe").write_bytes(wheel.read(item))
            elif "/licenses/" in item:
                wheel.extract(item, staging / "notices")
    if not (staging / "uv.exe").is_file():
        raise ValueError("No uv executable")


if __name__ == "__main__":
    for k in INPUTS:
        print(fetch(k).name, "OK")
