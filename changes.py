"""Local package observations and automatic, offline project checkpoints."""
from contextlib import contextmanager, nullcontext
from contextvars import ContextVar
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
import sys
import tempfile
import time
import zipfile

import discovery
from layout import WINDOWS, VENV_PY, site_dir, standard_link
from inventory import describe, environment_id, norm, packages, protected_source, shared_source
from project_context import locate

_CURRENT = ContextVar("active_change_log", default=None)


def root_for(folder):
    return locate(folder, discovery.load("options.json", {}).get("profiles", []))


def _file(root):
    return discovery.CACHE / "changes" / (environment_id(root) + ".json")


def _read(root):
    try:
        data = json.loads(_file(root).read_text("utf-8"))
    except FileNotFoundError:
        return dict(project=str(root), events=[])
    if Path(data["project"]) != root:
        raise ValueError("專案紀錄不符。")
    return data


def _write(data):
    path = _file(Path(data["project"]))
    path.parent.mkdir(parents=True, exist_ok=True)
    out = tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False)
    try:
        with out:
            json.dump(data, out, ensure_ascii=False)
        Path(out.name).replace(path)
    finally:
        Path(out.name).unlink(missing_ok=True)


@contextmanager
def _locked(root):
    """An OS lock is released even if a CLI process terminates unexpectedly."""
    current = _CURRENT.get()
    if current is not None and Path(current["project"]) == root:
        yield current
        return
    path = _file(root).with_suffix(".lock")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as stream:
        stream.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError("此專案有其他操作進行中。") from exc
        data = _read(root)
        token = _CURRENT.set(data)
        try:
            yield data
        finally:
            _CURRENT.reset(token)


def _target(root):
    found = [root / name for name in (".venv", "venv")
             if (root / name / "pyvenv.cfg").is_file()]
    return found[0] if len(found) == 1 else None


def _digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _archive_stamp(path):
    st = path.stat()
    return [st.st_size, st.st_mtime_ns, st.st_ino]


def _versions(path):
    return {norm(p["name"]): p["version"] for p in packages(dict(path=str(path), kind="venv"))}


def sample(root, target=None):
    """Ignore forwarded dist-info. Never store shell arguments or manifest contents."""
    path = target if target is not None else _target(root)
    files = {}
    if target is None:
        for f in root.iterdir():
            if (f.name.lower() in ("pyproject.toml", "uv.lock", "uv.toml", ".python-version")
                    or f.name.lower().startswith(("requirements", "constraints"))
                    and discovery.config_file(f.name)):
                if f.is_file() and not f.is_symlink():
                    files[f.name] = _digest(f)
    local, shared, source = {}, {}, None
    if path and path.resolve() == path:
        local = _versions(path)
        parent = shared_source(path)
        if parent:
            source = environment_id(parent)
        if parent and parent.is_dir():
            shared = _versions(parent)
    return dict(local=local, shared=shared, files=files, source=source)


def compare(before, after):
    rows = []
    for name in sorted(before["local"].keys() | after["local"].keys()):
        old = before["local"].get(name)
        new = after["local"].get(name)
        if old == new:
            continue
        a = old or before["shared"].get(name)
        b = new or after["shared"].get(name)
        rows.append(dict(name=name, action="changed" if a and b else "added" if b else "removed",
                         before=a, after=b, from_shared=not old and bool(a), to_shared=not new and bool(b)))
    files = sorted(k for k in before["files"].keys() | after["files"].keys()
                   if before["files"].get(k) != after["files"].get(k))
    counts = {kind:sum(row["action"] == kind for row in rows)
              for kind in ("added", "removed", "changed")}
    return dict(packages=rows, files=files, counts=counts)


def _event(data, action, delta, *, code=None, always=False):
    if not (always or code or delta["packages"] or delta["files"]):
        return
    active = data.get("active", {})
    data["events"].append(dict(time=time.time(), action=action, label=active.get("label", ""),
                               session=active.get("id"), exit_code=code, **delta))
    data["events"] = data["events"][-500:]


def _observe_external(data, current):
    if "last" in data:
        _event(data, "external", compare(data["last"], current))
    data["last"] = current


@contextmanager
def observe(folder, action, *, temporary=None):
    """Bracket a known operation. A gap between observations has no known actor."""
    root = root_for(folder)
    # Hold the project lock across a persistent operation, including a child
    # process, so another py-cuff cannot swap the venv underneath it.
    with (_locked(root) if temporary is None else nullcontext()) as journal:
        starting_point = journal.get("active") if journal else None
        if starting_point and _target(root) is None:
            raise ValueError("環境已被替換，拒絕覆寫。")
        before = sample(root, temporary)
        code = [0]
        try:
            yield code
        except BaseException as exc:
            code[0] = getattr(exc, "returncode", 130 if isinstance(exc, KeyboardInterrupt) else 1)
            raise
        finally:
            try:
                after = sample(root, temporary)
                with (nullcontext(journal) if journal is not None else _locked(root)) as data:
                    if temporary is None:
                        if not starting_point and data.get("active"):
                            # A new layer already exposes shared versions before
                            # its first install. Compare against that exact state.
                            before = data["active"]["baseline"]
                        _observe_external(data, before)
                        data["last"] = after
                    _event(data, action, compare(before, after), code=code[0])
                    _write(data)
            except (OSError, ValueError) as exc:
                print(f"py-cuff history: {exc}", file=sys.stderr)


def recent(limit=50):
    rows = []
    for path in (discovery.CACHE / "changes").glob("*.json"):
        try:
            data = json.loads(path.read_text("utf-8"))
            rows.extend(dict(row, project=data["project"]) for row in data["events"][-limit:])
        except (OSError, KeyError, ValueError, TypeError):
            continue
    return sorted(rows, key=lambda r: r["time"], reverse=True)[:limit]


def _identity(path):
    info = path.stat()
    return [info.st_dev, info.st_ino]


def _safe_target(root, active=None):
    options = discovery.load("options.json", {})
    target = _target(root)
    if (target is None or root in (Path.home(), root.parent, discovery.ROOT)
            or str(root).startswith("\\\\") or target.resolve() != target
            or any((root / name / "pyvenv.cfg").exists() for name in ("env", ".env"))
            or (target / "conda-meta").exists() or (target / "pyproject.toml").exists()):
        raise ValueError("僅支援單一專案 .venv 或 venv。")
    if active and (target.name != active["name"] or _identity(target) != active["identity"]):
        raise ValueError("環境已被替換，拒絕覆寫。")
    env = describe(target)
    if (not env or env["kind"] != "venv" or env["current"] or env["issue"]
            or not site_dir(target).is_dir()
            or any(target == p or target in p.parents for p in
                   (Path.cwd(), discovery.CACHE, discovery.ROOT, Path(sys.executable)))
            or protected_source(env, options, discovery.load("index.json", []))):
        raise ValueError("環境使用中、失效或受保護。")
    for p in options.get("profiles", []):
        if (p["id"] == env["id"]) != (Path(p["path"]) == root):
            raise ValueError("專案連結不符，請先檢查。")
    return target


def _walk(folder):
    pending = [folder]
    while pending:
        current = pending.pop()
        for path in current.iterdir():
            st = path.lstat()
            if stat.S_ISLNK(st.st_mode) and standard_link(folder, path):
                yield path, st
                continue
            if (stat.S_ISLNK(st.st_mode) or getattr(st, "st_file_attributes", 0) & 0x400
                    or path.name.lower() in (".git", ".hg", ".svn", "conda-meta")
                    or (path.name == "pyvenv.cfg" and current != folder)):
                raise ValueError("環境內含連結或其他專案，無法安全回滾。")
            if stat.S_ISDIR(st.st_mode):
                pending.append(path)
            elif not stat.S_ISREG(st.st_mode):
                raise ValueError("無法備份特殊檔案。")
            yield path, st


def _archive(root, active):
    if not isinstance(active["id"], str) or not re.fullmatch("[a-f0-9]{32}", active["id"]):
        raise ValueError("專案紀錄不符。")
    return _file(root).parent / (active["id"] + ".zip")


def _backup(root, data, target, label, *, automatic=False):
    baseline = sample(root)
    _observe_external(data, baseline)
    point = dict(id=secrets.token_hex(16), time=time.time(), label=label, automatic=automatic, name=target.name,
                 identity=_identity(target), baseline=baseline, size=0)
    archive = _archive(root, point)
    try:
        with zipfile.ZipFile(archive, "x", zipfile.ZIP_DEFLATED, compresslevel=1,
                             strict_timestamps=False) as z:
            for path, st in _walk(target):
                name = path.relative_to(target).as_posix()
                if stat.S_ISLNK(st.st_mode):
                    entry = zipfile.ZipInfo(name)
                    entry.create_system = 3
                    entry.external_attr = st.st_mode << 16
                    z.writestr(entry, os.fsencode(os.readlink(path)))
                else:
                    z.write(path, name)
                if stat.S_ISREG(st.st_mode):
                    point["size"] += st.st_size
        with zipfile.ZipFile(archive) as z:
            if z.testzip() or sample(root) != baseline or _identity(target) != point["identity"]:
                raise ValueError("備份驗證失敗。")
        point["digest"] = _digest(archive)
        point["stamp"] = _archive_stamp(archive)
        data["active"] = point
        _event(data, "auto-begin" if automatic else "begin", dict(packages=[], files=[]), always=True)
        _write(data)
    except BaseException:
        archive.unlink(missing_ok=True)
        raise
    return point


def ensure_checkpoint(root, target, *, allow_skip=False):
    """Keep the first baseline until commit/rollback, including across failed installs."""
    root, target = Path(root), Path(target)
    with _locked(root) as data:
        point = data.get("active")
        try:
            if target != _safe_target(root, point):
                raise ValueError("專案連結不符，請先檢查。")
        except ValueError as exc:
            # A lookup can still return an existing external interpreter. Never
            # create a checkpoint for an unrelated venv in the same directory.
            if allow_skip and not point:
                return dict(state="skipped", reason=str(exc))
            raise
        state = "reused" if point else "created"
        if point:
            archive = _archive(root, point)
            # Avoid re-reading a multi-GB backup on every invocation. A restore
            # always checks the complete digest before touching the live venv.
            if (not archive.is_file() or (point.get("stamp") != _archive_stamp(archive)
                                          and _digest(archive) != point["digest"])):
                raise ValueError("備份驗證失敗。")
            current = sample(root)
            if any(current[k] != point["baseline"][k] for k in ("shared", "source")):
                raise ValueError("共用套件已變更，無法完整還原。")
        else:
            point = _backup(root, data, target, "", automatic=True)
        return dict(state=state, session=point["id"], time=point["time"],
                    automatic=point.get("automatic", False), label=point["label"])


def _extract(z, fresh):
    if WINDOWS:
        z.extractall(fresh)
        return
    # Extract ordinary files first. Never write through a restored symlink.
    links, directories = [], []
    for entry in z.infolist():
        rel = Path(entry.filename)
        if rel.is_absolute() or ".." in rel.parts or not rel.parts:
            raise ValueError("備份驗證失敗。")
        mode = entry.external_attr >> 16
        if stat.S_ISLNK(mode):
            links.append((fresh / rel, os.fsdecode(z.read(entry))))
            continue
        path = Path(z.extract(entry, fresh))
        if entry.is_dir():
            directories.append((path, mode & 0o777))
        else:
            path.chmod(mode & 0o777)
    for path, dest in links:
        path.symlink_to(dest)
    if not all(standard_link(fresh, path) for path, _ in links):
        raise ValueError("備份驗證失敗。")
    for path, mode in reversed(directories):
        path.chmod(mode)


def _restore(root, target, archive, point):
    if _digest(archive) != point["digest"]:
        raise ValueError("備份驗證失敗。")
    # Both renames stay on the same volume, even if the backup lives on another drive.
    stage = Path(tempfile.mkdtemp(prefix=".py-cuff-restore-", dir=root)).resolve()
    fresh, old = stage/"new", stage/"previous"
    try:
        with zipfile.ZipFile(archive) as z:
            _extract(z, fresh)
        if (not describe(fresh) or _versions(fresh) != point["baseline"]["local"]
                or not (fresh / VENV_PY).is_file()):
            raise ValueError("備份驗證失敗。")
        _safe_target(root, point)
        target.rename(old)
        try:
            fresh.rename(target)
            if sample(root)["local"] != point["baseline"]["local"]:
                raise ValueError("備份驗證失敗。")
        except BaseException:
            if target.exists() and not fresh.exists():
                target.rename(fresh)
            old.rename(target)
            raise
    finally:
        if not old.exists() and stage.parent == root:
            shutil.rmtree(stage)
    return stage


def manage(folder, action, *, label="", apply=False, limit=30):
    root = root_for(folder)
    with _locked(root) as data:
        point = data.get("active")
        result = dict(project=str(root), action=action, active=bool(point))
        if action == "begin":
            if len(label) > 100 or any(not c.isprintable() for c in label):
                raise ValueError("請使用 100 字以內的單行標籤。")
            if point:
                raise ValueError("已有檢查點，請先 commit 或 rollback。")
            if not any(os.path.lexists(root / name) for name in (".venv", "venv")):
                from project_sync import prepare
                prepare(root, setup_only=True)
            point = _backup(root, data, _safe_target(root), label)
            return dict(result, active=True, label=label, bytes=point["size"], session=point["id"])
        current = sample(root)
        _observe_external(data, current)
        _write(data)
        if action == "history":
            return dict(result, events=data["events"][-limit:][::-1])
        if not point:
            if action != "diff":
                raise ValueError("找不到檢查點，請先執行 py-cuff begin。")
            last = next((e for e in reversed(data["events"]) if not e["action"].startswith("sandbox")
                         and (e["packages"] or e["files"])), None)
            return dict(result, previous=last["action"] if last else None,
                        **{k:last[k] if last else [] for k in ("packages", "files")})
        delta = compare(point["baseline"], current)
        if action == "commit":
            # A user can release a checkpoint even if an external tool has
            # replaced the venv and a restore is no longer safe.
            archive = _archive(root, point)
            _event(data, action, delta, always=True)
            data.pop("active")
            _write(data)
            archive.unlink(missing_ok=True)
            return dict(result, **delta, active=False, label=point["label"], session=point["id"])
        target = _safe_target(root, point)
        size = sum(st.st_size for _, st in _walk(target) if stat.S_ISREG(st.st_mode))
        result.update(delta, label=point["label"], session=point["id"], bytes_delta=size-point["size"],
                      shared_changed=any(current[k] != point["baseline"][k] for k in ("shared", "source")),
                      target=str(target))
        if action == "rollback":
            planned = compare(current, point["baseline"])
            result.update(packages=planned["packages"], counts=planned["counts"],
                          bytes_delta=-result["bytes_delta"])
        if action == "diff" or (action == "rollback" and not apply):
            return result
        archive = _archive(root, point)
        if action != "rollback":
            raise ValueError("未知操作。")
        if result["shared_changed"]:
            raise ValueError("共用套件已變更，無法完整還原。")
        stage = _restore(root, target, archive, point)
        data["last"] = sample(root)
        _event(data, action, compare(current, data["last"]), always=True)
        data.pop("active")
        _write(data)
        archive.unlink(missing_ok=True)
        if (stage.parent != root or stage.resolve() != stage or _identity(stage/"previous") != point["identity"]
                or list(stage.iterdir()) != [stage/"previous"]):
            raise ValueError("環境已被替換，拒絕覆寫。")
        shutil.rmtree(stage)
        return dict(result, active=False)


def has_checkpoint(path):
    path = Path(path)
    point = _read(path.parent).get("active")
    return bool(point and point["name"] == path.name)


def display(report, t=str):
    def show(delta):
        for p in delta["packages"]:
            a = (p["before"] or "—") + (" [shared]" if p["from_shared"] else "")
            b = (p["after"] or "—") + (" [shared]" if p["to_shared"] else "")
            sign = {"added": "+", "removed": "-", "changed": "~"}[p["action"]]
            print(f"  {sign} {p['name']}  {a} → {b}")
        for filename in delta["files"]:
            print(f"  * {filename}")

    if "events" in report:
        for event in report["events"]:
            stamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(event["time"]))
            code = f' [exit {event["exit_code"]}]' if event["exit_code"] else ""
            print(stamp, event.get("project", ""), event["action"] + code, event["label"])
            show(event)
        if not report["events"]:
            print(t("尚無環境變更紀錄。"))
        return
    print(report["project"], report.get("label", ""))
    if report["action"] == "begin":
        print(t("已建立本機檢查點。"), f'{report["bytes"]:,} bytes')
        return
    if not report.get("session"):
        print(t("沒有檢查點，僅顯示最近一次觀察到的變更。"))
    if report["action"] == "rollback":
        print(t("回滾前 → 回滾後"))
    if report.get("counts"):
        n = report["counts"]
        print(t("新增套件"), n["added"], t("已移除套件數"), n["removed"], t("版本或來源變更"), n["changed"])
    show(report)
    if "bytes_delta" in report:
        print(t("專案環境檔案大小變化"), f'{report["bytes_delta"]:+,} bytes')
    if report.get("shared_changed"):
        print(t("共用套件已變更，無法完整還原。"))
    if report["files"]:
        print(t("專案依賴檔只追蹤變動，回滾不會覆寫。"))
    if report["action"] == "rollback":
        if report["active"]:
            print(t("僅預覽。加上 --apply 將整個環境目錄還原到檢查點。"), report["target"])
            print(t("環境內新增的檔案也會移除，請先移出個人檔案。"))
        else:
            print(t("已回滾專案環境。"))
    elif report["action"] == "commit":
        print(t("已保留變更並釋放檢查點。"))
    elif not report["packages"] and not report["files"]:
        print(t("未發現套件或依賴檔變更。"))
