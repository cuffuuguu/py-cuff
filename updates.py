"""Read public release metadata only. No downloads of packages or changes to environments."""
import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPException
from urllib.request import Request, urlopen

import runtime_upgrade as runtime
import self_update
from version import VERSION
from layout import WINDOWS, NVCC
from discovery import load, save
from inventory import describe, packages

CACHE = "updates.json"
PREFS = "update-settings.json"
INTERVAL = 24 * 60 * 60
TAG = "cp" + "".join(runtime.PYTHON.split(".")[:2])
SOURCES = {
    "torch": ("PyTorch", "https://pypi.org/pypi/torch/json", runtime.TORCH),
    "wheel": (f"PyTorch {runtime.BACKEND} / {TAG} / {runtime.WHEEL_PLATFORM}",
              f"https://download.pytorch.org/whl/{runtime.BACKEND}/torch/", runtime.TORCH),
    "python": ("Python", "https://www.python.org/downloads/windows/" if WINDOWS else "https://www.python.org/downloads/source/", runtime.PYTHON),
    "cuda": ("CUDA Toolkit", "https://pypi.org/pypi/cuda-toolkit/json", runtime.CUDA),
    "app": ("py-cuff", self_update.API, VERSION),
}


def _number(value):
    if not re.fullmatch(r"\d+\.\d+\.\d+", value):
        raise ValueError("Not a stable release")
    return tuple(map(int, value.split(".")))


def parse(name, body):
    if name == "python":
        plain = re.sub(r"<[^>]*>", "", body)
        match = re.search(r"Latest Python (?:3 )?Release\s*-\s*Python (3\.\d+\.\d+)\b", plain)
        if not match:
            raise ValueError("Missing release")
        return match[1]
    if name == "wheel":
        suffix = re.escape(f"{runtime.BACKEND}-{TAG}-{TAG}-{runtime.WHEEL_PLATFORM}.whl")
        matches = re.findall(r"torch-(\d+\.\d+\.\d+)(?:%2B|\+)" + suffix, body, re.I)
        return max(matches, key=_number)
    info = json.loads(body)["info"]
    if info.get("yanked"):
        raise ValueError("Withdrawn release")
    _number(info["version"])
    return info["version"]


def fetch(name):
    if name == "app":
        return self_update.latest()[0]
    url = SOURCES[name][1]
    request = Request(url, headers={"User-Agent": "py-cuff release checker"})
    with urlopen(request, timeout=10) as response:
        body = response.read(8_000_001)
    if len(body) > 8_000_000:
        raise ValueError("Release metadata too large")
    return parse(name, body.decode("utf-8"))


def installed():
    """Inspect the managed release, not an arbitrary python on PATH."""
    env = describe(runtime.ENV)
    torch = ""
    if env and not env["issue"]:
        torch = next((p["version"] for p in packages(env) if p["name"] == "torch"), "")
    version, _, build = torch.partition("+")
    kit = (runtime.TOOLS / f"cuda_toolkit-{runtime.CUDA}.dist-info/METADATA").is_file()
    return dict(app=VERSION, python=env["version"] if env and not env["issue"] else "",
                torch=version, wheel=version if build == runtime.BACKEND else "",
                cuda=runtime.CUDA if kit and (runtime.KIT / "bin" / NVCC).is_file() else "")


def auto_enabled():
    return load(PREFS, {}).get("auto", True) is True


def set_auto(enabled):
    save(PREFS, {"auto": bool(enabled)})


def _query(name):
    try:
        return fetch(name)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, EOFError, HTTPException):
        return None


def check():
    previous = load(CACHE, {}).get("sources", {})
    entries = {}
    with ThreadPoolExecutor(max_workers=5) as pool:
        for name, value in zip(SOURCES, pool.map(_query, SOURCES)):
            url = SOURCES[name][1]
            prior = previous.get(name, {})
            if prior.get("url") != url:
                prior = {}
            entries[name] = dict(url=url, latest=value or prior.get("latest", ""),
                                 stale=value is None, checked=int(time.time()) if value else prior.get("checked", 0))
    data = dict(time=int(time.time()), sources=entries)
    save(CACHE, data)
    return data


def report(busy=False):
    cache = load(CACHE, {})
    current = installed()
    rows = []
    for name, (label, url, pin) in SOURCES.items():
        entry = cache.get("sources", {}).get(name, {})
        if entry.get("url") != url:
            entry = {}
        latest = entry.get("latest", "")
        local = current.get(name, "")
        status = "pending"
        if entry.get("stale") or (latest and time.time() - entry.get("checked", 0) >= INTERVAL):
            status = "unavailable"
        elif latest:
            try:
                if name == "app" and _number(latest) < _number(VERSION):
                    status = "ahead"
                else:
                    status = "new" if _number(latest) > _number(local or pin) else ("current" if local else "absent")
            except (TypeError, ValueError):
                status = "unavailable"
        rows.append(dict(name=name, label=label, installed=local, pinned=pin, latest=latest,
                         status=status, checked=entry.get("checked", 0), url=url))
    return dict(auto=auto_enabled(), checking=busy, time=cache.get("time", 0), rows=rows,
                available=[r["label"] for r in rows if r["status"] == "new"])


class Checker:
    def __init__(self):
        self.lock = threading.Lock()
        self.running = False
        self.retry_after = 0

    def start(self, manual=False):
        with self.lock:
            if self.running:
                return
            if not manual:
                if time.time() < self.retry_after or not auto_enabled():
                    return
                cached = load(CACHE, {})
                age = time.time() - cached.get("time", 0)
                if 0 <= age < INTERVAL and "app" in cached.get("sources", {}):
                    return
            self.running = True

        def work():
            try:
                check()
            except Exception:
                # Never block normal environment management on a checker failure.
                self.retry_after = time.time() + 3600
            finally:
                self.running = False
        threading.Thread(target=work, name="py-cuff-updates", daemon=True).start()


def display(data, t):
    print(t("自動檢查更新"), t("已開啟" if data["auto"] else "已關閉"))
    if data["checking"]:
        print(t("正在檢查更新"))
    labels = {"unavailable":"查詢失敗", "pending":"尚未檢查", "new":"有新版本", "ahead":"本機版本較新",
              "current":"已是最新版", "absent":"尚未安裝"}
    for row in data["rows"]:
        stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(row["checked"])) if row["checked"] else "—"
        print(f"{row['label']:32} {row['installed'] or '—':10} → {row['latest'] or '—':10} "
              f"{t(labels[row['status']])}   {stamp}")
    if "py-cuff" in data["available"]:
        print("py-cuff self-update")
    print(t("自動檢查不會安裝更新。"))
