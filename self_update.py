"""User-initiated updates from the official stable release only."""
import hashlib
from http.client import HTTPException
import json
import os
from pathlib import Path
import re
import shutil
import ssl
import subprocess
import tempfile
import time
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from discovery import BUNDLED, ROOT
from version import VERSION

REPO = "cuffuuguu/py-cuff"
ORIGIN = "https://github.com/" + REPO
API = "https://api.github.com/repos/" + REPO + "/releases/latest"
SETUP = "py-cuff-setup-x64.exe"
SUMS = "SHA256SUMS.txt"
MAX_SIZE = 256 * 1024 * 1024
HOSTS = {"api.github.com", "github.com", "release-assets.githubusercontent.com",
         "objects.githubusercontent.com", "github-releases.githubusercontent.com"}


def number(value):
    if not isinstance(value, str) or not re.fullmatch(r"(?:0|[1-9]\d{0,4})(?:\.(?:0|[1-9]\d{0,4})){2}", value):
        raise ValueError("Invalid stable version")
    return tuple(map(int, value.split(".")))


def parse_latest(data):
    tag = data["tag_name"]
    if data.get("draft") is not False or data.get("prerelease") is not False or not tag.startswith("v"):
        raise ValueError("Not a stable GitHub release")
    number(tag[1:])
    if data["html_url"] != ORIGIN + "/releases/tag/" + tag:
        raise ValueError("Unexpected release URL")
    return tag[1:]


def _trusted(url):
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.netloc not in HOSTS:
        raise ValueError("Unexpected GitHub download host")


class Redirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _trusted(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _get(url, limit, dst=None):
    _trusted(url)
    for attempt in range(2):
        try:
            return _read(url, limit, dst)
        except (OSError, HTTPException) as exc:
            # Older Anaconda builds can lack a current CA chain. For the public
            # release manifest only, retry through Windows' own TLS trust store.
            if (os.name == "nt" and url == API and dst is None and
                    isinstance(getattr(exc, "reason", exc), ssl.SSLCertVerificationError)):
                system = Path(os.environ["SystemRoot"]) / "System32"
                if (system / "curl.exe").is_file():
                    try:
                        body = subprocess.check_output(
                            [str(system / "curl.exe"), "-q", "--fail", "--silent", "--proto", "=https",
                             "--max-filesize", str(limit), "--max-time", "15", API],
                            cwd=system, timeout=20, creationflags=subprocess.CREATE_NO_WINDOW)
                    except (OSError, subprocess.SubprocessError) as error:
                        raise ValueError("Windows HTTPS check failed.") from error
                    if len(body) > limit:
                        raise ValueError("Release metadata too large")
                    return body
            if attempt or (dst is not None and dst.exists()):
                raise ValueError("GitHub download failed. Try again later.") from exc
            time.sleep(.5)


def _read(url, limit, dst):
    request = Request(url, headers={"User-Agent": "py-cuff/"+VERSION, "Cache-Control":"no-cache"})
    with build_opener(Redirect()).open(request, timeout=40 if dst else 12) as response:
        _trusted(response.geturl())
        if response.status != 200:
            raise ValueError("Unexpected HTTP status")
        if dst is None:
            blob = response.read(limit+1)
            if len(blob) > limit:
                raise ValueError("Release metadata too large")
            return blob
        digest = hashlib.sha256()
        size = 0
        with dst.open("xb") as f:
            for block in iter(lambda: response.read(512*1024), b""):
                size += len(block)
                if size > limit:
                    raise ValueError("Unexpected installer length")
                digest.update(block)
                f.write(block)
        if size != limit:
            raise ValueError("Incomplete installer")
        return digest.hexdigest()


def latest():
    data = json.loads(_get(API, 1_000_000))
    return parse_latest(data), data


def asset(data, name):
    matching = [a for a in data["assets"] if a.get("name") == name]
    if len(matching) != 1:
        raise ValueError("Missing or duplicate release asset: " + name)
    info = matching[0]
    expected = ORIGIN + "/releases/download/" + data["tag_name"] + "/" + name
    if (info.get("state") != "uploaded" or info.get("browser_download_url") != expected
            or type(info.get("size")) is not int or not 0 < info["size"] <= MAX_SIZE
            or not re.fullmatch("sha256:[0-9a-f]{64}", info.get("digest") or "")):
        raise ValueError("Invalid release asset: " + name)
    return expected, info["size"], info["digest"][7:]


def download(data, folder):
    parse_latest(data)
    url, size, expected = asset(data, SETUP)
    sums_url, length, sums_digest = asset(data, SUMS)
    if length > 16384:
        raise ValueError("Invalid SHA256SUMS.txt")
    sums = _get(sums_url, length)
    if len(sums) != length or hashlib.sha256(sums).hexdigest() != sums_digest:
        raise ValueError("Invalid SHA256SUMS.txt")
    if sums.decode("ascii").strip().split() != [expected, SETUP]:
        raise ValueError("Installer checksum mismatch")
    path = folder / SETUP
    if _get(url, size, path) != expected:
        raise ValueError("Installer checksum mismatch")
    return path


def _git(*args):
    return subprocess.check_output(
        ["git", "-C", str(ROOT), *args], stdin=subprocess.DEVNULL, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace", timeout=90,
        env=dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="Never"),
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).strip()


def update_source(version):
    # Never replace a modified checkout, including untracked or ignored local state.
    if not (ROOT / ".git").is_dir():
        raise ValueError("Update the source manually or use a Git checkout of the official repository.")
    try:
        if (_git("branch", "--show-current") != "main"
                or _git("remote", "get-url", "origin") not in (ORIGIN, ORIGIN + ".git")
                or _git("status", "--porcelain")):
            raise ValueError("Update requires a clean main branch with the official origin.")
        _git("fetch", "--no-tags", "origin", "refs/tags/v" + version)
        commit = _git("rev-parse", "--verify", "FETCH_HEAD^{commit}")
        if _git("show", commit + ":version.py") != 'VERSION = "' + version + '"':
            raise ValueError("Release and source versions do not match.")
        _git("merge-base", "--is-ancestor", "HEAD", commit)
        _git("merge", "--ff-only", "--no-overwrite-ignore", commit)
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError("Git could not fast-forward. Check the repository and network.") from exc


def stage(data, home, gui_port=0):
    """Unpack next to the installation, validate it and delegate the file swap."""
    version = parse_latest(data)
    if number(version) <= number(VERSION):
        raise ValueError("Refusing to downgrade or reinstall")
    if home.is_symlink() or home.resolve() != home:
        raise ValueError("Linked installation directories are unsupported")
    if shutil.disk_usage(home).free < 512*1024**2:
        raise ValueError("At least 512 MiB free space required")
    temp = Path(tempfile.mkdtemp(prefix=".update-", dir=home))
    try:
        package = download(data, temp)
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.run([str(package), "/S", "/PORTABLE"], cwd=temp, check=True, timeout=300,
                       creationflags=flags)
        extracted = temp / "py-cuff-portable"
        if not (extracted / "portable.flag").is_file():
            raise ValueError("Failed to stage portable installation")
        actual = subprocess.check_output([str(extracted / "bin/py-cuff.exe"), "--version"],
                                         cwd=extracted, text=True, timeout=30, creationflags=flags)
        if actual.strip() != "py-cuff " + version:
            raise ValueError("Unexpected installer version")
        package.unlink()
        runner = temp / "UpdateHost.exe"
        shutil.copyfile(home / "app/UpdateHost.exe", runner)
        subprocess.Popen([str(runner), str(os.getpid()), version, str(gui_port)], cwd=temp,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=flags, close_fds=True)
    except Exception:
        shutil.rmtree(temp, ignore_errors=True)
        raise


def apply(expected=None, gui_port=0):
    # Revalidate online. The cache and UI are never trusted as download sources.
    try:
        version, data = latest()
        if number(version) <= number(VERSION):
            return dict(state="current", version=VERSION)
        if expected is not None and expected != version:
            raise ValueError("A different release is now available. Check again.")
        if BUNDLED:
            stage(data, ROOT.parent, gui_port)
        else:
            update_source(version)
        return dict(state="restarting" if BUNDLED else "updated", version=version)
    except (KeyError, AttributeError, TypeError, json.JSONDecodeError, subprocess.SubprocessError) as exc:
        raise ValueError("Could not verify or stage the GitHub release.") from exc
