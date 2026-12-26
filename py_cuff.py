"""py-cuff • loopback-only launcher, Python 3.9+, standard library."""
from layout import WINDOWS, UV
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import subprocess
import threading
import time
import webbrowser
import gpu
import changes
import interpreters
import shared_env
import records
import cleanup
import compatibility
import research
import storage
import runtime_upgrade
import updates
import self_update
from version import VERSION
from language import ENGLISH, translate

from discovery import CACHE, ROOT, load, save
from inventory import packages, require_writable
from operations import build, LABELS, run
from storage import duplicates, measure
from workspace import Workspace


class App:
    def __init__(self):
        self.ws = Workspace()
        self.jobs = []
        self.audit = {}
        self.audit_stop = threading.Event()
        self.checker = updates.Checker()
        self.updating = False
        self.port = 0
        self.restart = None
        self.lock = threading.Lock()
        self.last_seen = time.monotonic()

    def launch(self, data, preview):
        action = data["action"]
        runtime = action in ("runtime-install", "runtime-check")
        if not runtime:
            env = self.ws.environment(data["id"])
            if action in ("install", "upgrade", "remove", "sync", "add", "drop", "bootstrap"):
                require_writable(self.ws, env)
        if runtime:
            make_default = action == "runtime-install" and data.get("default") is True
            cmd = "py-cuff upgrade " + ("--check" if action == "runtime-check" else "--apply")
            if make_default:
                cmd += " --default"
            if preview:
                return dict(**runtime_upgrade.plan(), cmd=cmd)
            label = "驗證 GPU 環境" if action == "runtime-check" else "並存安裝 GPU 環境"
            path = str(runtime_upgrade.ENV)
        elif action == "python-remove":
            if env["kind"] != "system":
                raise ValueError("無法確認原生解除安裝方式，禁止直接刪除目錄。")
            if preview:
                with self.ws.lock:
                    return interpreters.preview(self.ws, env["id"])
            if data.get("confirmation") != env["exe"] or not data.get("token"):
                raise ValueError("請重新檢查依賴並輸入完整的 Python 執行檔路徑。")
            label, path = "解除安裝 Python", env["path"]
            cmd = "py-cuff python remove " + env["id"]
        elif action == "shared":
            plan = shared_env.plan(self.ws, env, data)
            if preview:
                return plan
            cmd = plan["cmd"]
            if data.get("specs") != plan["specs"]:
                raise ValueError("套件清單已變更，請重新預覽。")
            label, path = "建立超集合", plan["target"]
        else:
            argv = build(env, data, self.ws.options["tools"])
            # Reuse the local cache on future uv installs into this volume.
            if (self.ws.options.get("sharedSettings", {}).get("local")
                    and Path(argv[0]).name.lower() == UV
                    and Path(env["path"]).drive.lower() == CACHE.drive.lower()
                    and action in ("sync","add","drop","install","upgrade")):
                argv.extend(["--cache-dir", str(CACHE / "uv-cache"), "--link-mode", "hardlink"])
            cmd = subprocess.list2cmdline(argv)
            label, path = LABELS[action], data["target"] if action == "create" else env["path"]
        if preview:
            return dict(cmd=cmd)
        if action != "python-remove" and data.get("cmd") != cmd:
            raise ValueError("指令已變更，請重新預覽。")
        with self.lock:
            if self.updating or (self.jobs and self.jobs[0]["state"] == "running"):
                raise ValueError("請等待目前的操作完成。")
            if action == "python-remove" and (self.audit.get("running") or self.ws.status.get("active")):
                raise ValueError("請等待目前的操作完成。")
            job = dict(id=secrets.token_hex(6), name=label, path=path,
                       cmd=cmd, state="running", log="", time=int(time.time()))
            self.jobs = [job] + self.jobs[:29]

        def execute():
            def output(line):
                job["log"] = (job["log"] + line)[-32000:]
            try:
                if runtime:
                    if action == "runtime-check":
                        runtime_upgrade.verify(output)
                    else:
                        runtime_upgrade.upgrade(self.ws, output, make_default)
                    job["state"] = "done"
                    return
                if action == "python-remove":
                    interpreters.remove(self.ws, data, output)
                    job["state"] = "done"
                    return
                if action == "shared":
                    shared_env.build_shared(self.ws, env, job, plan, output)
                    job["state"] = "done"
                    return
                if action not in ("export", "check", "create"):
                    with self.ws.lock:
                        profiles = [p for p in self.ws.options.get("profiles", []) if p["id"] == env["id"]]
                        for profile in profiles or [dict(path=env["project"], toolkit="")]:
                            records.snapshot(env, profile["path"], profile["toolkit"], LABELS[action] + "前")
                if (action not in ("export", "check", "create") and env["kind"] == "venv"
                        and Path(env["path"]).name.lower() in (".venv", "venv")):
                    with changes.observe(Path(env["path"]).parent, "manager " + action):
                        changes.ensure_checkpoint(Path(env["path"]).parent, env["path"])
                        result = run(env, argv, output)
                else:
                    result = run(env, argv, output, action == "export")
                if action == "export":
                    job.update(download=result, filename="environment.yml" if env["kind"] == "conda" else "requirements.txt")
                if action == "create":
                    with self.ws.lock:
                        self.ws.known.add(job["path"])
                        self.ws.refresh()
                job["state"] = "done"
            except Exception as exc:
                output("\n" + str(exc))
                job["state"] = "failed"
        threading.Thread(target=execute, daemon=True).start()
        return job

    def api(self, name, data):
        self.last_seen = time.monotonic()
        ws = self.ws
        if name == "self-update":
            expected = data.get("version")
            if self_update.number(expected) <= self_update.number(VERSION):
                raise ValueError("沒有可用的新版。")
            with self.lock, ws.lock:
                if (self.updating or self.checker.running or ws.status.get("active") or self.audit.get("running")
                        or any(j["state"] == "running" for j in self.jobs)):
                    raise ValueError("請等待目前的操作完成。")
                self.updating = True
            try:
                result = self_update.apply(expected, self.port)
                if result["state"] == "current":
                    self.updating = False
                return result
            except Exception:
                self.updating = False
                raise
        if self.updating and name != "status":
            raise ValueError("正在套用更新，請稍後重新開啟 py-cuff。")
        if name != "status":
            with ws.lock:
                ws.options.update(load("options.json", {}))
        if name == "status":
            return dict(revision=ws.revision, scan=ws.status, latest=self.jobs[0] if self.jobs else None)
        if name == "updates":
            if type(data.get("auto")) is bool:
                updates.set_auto(data["auto"])
            self.checker.start(manual=data.get("refresh") is True)
            return updates.report(self.checker.running)
        if name == "state":
            return dict(**ws.snapshot(), translations=ENGLISH)
        if name == "language":
            with ws.lock:
                ws.options["lang"] = "en" if data.get("lang") == "en" else "zh"
                save("options.json", ws.options)
                return ws.options["lang"]
        if name == "union":
            return dict(**shared_env.union(ws, data.get("selected")), runtimes=research.inspect(ws))
        if name == "compare":
            return research.compare(ws, data)
        if name == "reuse":
            return research.reuse_options(ws, data["id"])
        if name == "auditStatus":
            return self.audit
        if name == "auditStop":
            if data.get("token") == self.audit.get("token"):
                self.audit_stop.set()
            return {}
        if name == "verify":
            with self.lock:
                if self.audit.get("running"):
                    raise ValueError("比對進行中。")
                job = dict(token=secrets.token_hex(6), running=True, done=0, total=0,
                           name=data["name"], version=data["version"])
                self.audit = job
                self.audit_stop.clear()

            def verify():
                try:
                    job["result"] = storage.audit(ws.data["envs"], job["name"], job["version"], True,
                                                  self.audit_stop.is_set,
                                                  lambda n,t:job.update(done=n,total=t))
                except InterruptedError:
                    job["error"] = "已停止"
                except Exception as exc:
                    job["error"] = str(exc)
                finally:
                    job["running"] = False
            threading.Thread(target=verify, daemon=True).start()
            return job
        if name == "retirePreview":
            return cleanup.preview(ws)
        if name == "audit":
            return storage.audit(ws.data["envs"], data["name"], data["version"], data.get("verify") is True)
        if name == "retire":
            with self.lock, ws.lock:
                if (self.jobs and self.jobs[0]["state"] == "running") or self.audit.get("running"):
                    raise ValueError("仍有套件操作進行中。")
                cleanup.retire(ws, ws.environment(data["id"]), data)
                return ws.snapshot()
        if name == "records":
            return load("records.json", [])
        if name == "record":
            return records.record(data["key"])
        if name == "snapshot":
            with ws.lock:
                e = ws.environment(data["id"])
                return records.snapshot(e, e["project"], "", "手動備份")
        if name == "restore":
            entry = records.record(data["key"])
            return self.api("profile", entry)
        if name == "useShared":
            with ws.lock:
                shared_env.use_shared(ws, Path(data["path"]), ws.environment(data["id"]),
                                      data.get("toolkit", ""), data.get("reviewed") is True)
                return ws.snapshot()
        if name == "gpu":
            return dict(**gpu.report(ws.data["envs"]), release=runtime_upgrade.plan())
        if name == "doctor":
            from diagnostics import report
            return report()
        if name == "terminal":
            project = data.get("project")
            if project and not any(p["path"] == project for p in ws.options.get("profiles", [])):
                raise ValueError("請先儲存專案。")
            selected = ws.environment(data["id"]) if data.get("id") else None
            if selected:
                require_writable(ws, selected)
            gpu.terminal(selected, data.get("toolkit"), project)
            return {}
        if name in ("profile", "unlink"):
            with ws.lock:
                folder = Path(data["path"].strip())
                profiles = [p for p in ws.options.get("profiles", []) if Path(p["path"]) != folder]
                if name == "profile":
                    if not folder.is_absolute() or not folder.is_dir():
                        raise ValueError("請指定已存在的專案資料夾。")
                    e = ws.environment(data["id"])
                    if e["issue"]:
                        raise ValueError(e["issue"])
                    if e["id"] == ws.options.get("shared"):
                        compatibility.check(folder, e)
                    toolkit = data.get("toolkit", "")
                    if toolkit and not any(k["path"] == toolkit and k["compiler"] for k in gpu.toolkits()):
                        raise ValueError("請選擇有效的 Toolkit。")
                    profiles.insert(0, dict(path=str(folder), id=e["id"], toolkit=toolkit))
                    ws.known.add(str(folder))
                records.before_link(ws, folder, "變更連結前" if name == "profile" else "解除連結前")
                ws.refresh()
                ws.options["profiles"] = profiles
                save("options.json", ws.options)
                return ws.snapshot()
        if name == "refresh":
            ws.refresh()
            return ws.snapshot()
        if name == "scan":
            ws.start_scan(data.get("path", "").strip())
            return ws.status
        if name == "stop":
            ws.stop.set()
            return {}
        if name == "packages":
            return packages(ws.environment(data["id"]))
        if name == "duplicates":
            groups = duplicates(ws.data["envs"])
            for group in groups:
                group["ai"] = research.ai_package(group["name"])
            return groups
        if name == "measure":
            return measure(ws.data["envs"], data["name"], data["version"])
        if name == "jobs":
            return self.jobs
        if name == "changes":
            return changes.recent()
        if name in ("preview", "run"):
            return self.launch(data, name == "preview")
        if name in ("pin", "tools"):
            with ws.lock:
                if name == "pin":
                    ident = data["id"]
                    pins = ws.options["pins"]
                    if ident in pins:
                        pins.remove(ident)
                    else:
                        ws.environment(ident)
                        pins.append(ident)
                else:
                    tools = {}
                    for tool in ("uv", "conda"):
                        value = data.get(tool, "").strip().strip('"')
                        if value:
                            p = Path(value)
                            if not p.is_absolute() or not p.is_file() or p.name.lower() != tool + (".exe" if WINDOWS else "") or not os.access(p, os.X_OK):
                                raise ValueError(f"請指定有效的 {tool} 完整路徑。")
                            tools[tool] = str(p)
                    ws.options["tools"] = tools
                save("options.json", ws.options)
                return ws.snapshot()
        if name == "browse":
            if not WINDOWS and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
                raise ValueError("請直接輸入完整路徑。")
            try:
                import tkinter as tk
                from tkinter import filedialog
            except ImportError as exc:
                raise ValueError("請直接輸入完整路徑。") from exc
            try:
                root = tk.Tk()
            except tk.TclError as exc:
                raise ValueError("請直接輸入完整路徑。") from exc
            root.withdraw()
            root.attributes("-topmost", True)
            try:
                directory = filedialog.askdirectory(parent=root, title="選擇資料夾")
                return directory.replace("/", "\\") if WINDOWS else directory
            finally:
                root.destroy()
        if name in ("folder", "edit", "variables"):
            system = Path(os.environ.get("SYSTEMROOT", "/usr")) / "System32"
            if not WINDOWS and name == "variables":
                raise ValueError("請在終端機調整環境變數。")
            if name == "variables":
                subprocess.Popen([str(system / "rundll32.exe"), "sysdm.cpl,EditEnvironmentVariables"], cwd=system)
            elif name == "edit":
                p = data["path"]
                if not any(f["path"] == p for f in ws.data["configs"]) or not Path(p).is_file():
                    raise ValueError("檔案已移動，請重新整理。")
                if WINDOWS:
                    subprocess.Popen([str(system / "notepad.exe"), p])
                else:
                    subprocess.Popen(["xdg-open", p])
            else:
                p = Path(data["path"])
                if not p.is_absolute() or not p.is_dir() or str(p).startswith("\\\\"):
                    raise ValueError("找不到本機資料夾。")
                if WINDOWS:
                    os.startfile(str(p))
                else:
                    subprocess.Popen(["xdg-open", str(p)])
            return {}
        raise ValueError("無效的請求。")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, body, mime="application/json", status=200):
        if mime == "application/json":
            body = json.dumps(body, ensure_ascii=False)
        payload = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        if self.path == "/version" and self.headers.get("Host") == self.server.host:
            return self.reply(dict(version=VERSION, updating=self.server.app.updating))
        files = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
                 "/lab.js": ("lab.js", "text/javascript"),
                 "/style.css": ("style.css", "text/css"), "/art.svg": ("art.svg", "image/svg+xml"),
                 "/logo.svg": ("logo.svg", "image/svg+xml")}
        if self.path not in files or self.headers.get("Host") != self.server.host:
            return self.send_error(404)
        file, mime = files[self.path]
        content = (ROOT / "web" / file).read_text(encoding="utf-8")
        self.reply(content.replace("__TOKEN__", self.server.token), mime)

    def do_POST(self):
        if (self.headers.get("Host") != self.server.host or
                self.headers.get("Origin") != "http://" + self.server.host or
                self.headers.get("X-py-cuff") != self.server.token or
                not self.path.startswith("/api/")):
            return self.send_error(403)
        try:
            size = int(self.headers["Content-Length"])
            if not 0 <= size <= 1048576:
                raise ValueError("請求過長。")
            data = json.loads(self.rfile.read(size))
            value = self.server.app.api(self.path[5:], data)
        except Exception as exc:
            message = str(exc) or "請重新整理後再試。"
            if self.server.app.ws.options.get("lang") == "en":
                message = translate(message)
            return self.reply(dict(error=message), status=400)
        try:
            self.reply(value)
        finally:
            if self.path == "/api/self-update" and value["state"] in ("restarting", "updated"):
                self.server.app.restart = value["state"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--port", type=int, default=0)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        server.app = app = App()
        app.port = server.server_port
        server.token = secrets.token_urlsafe()
        server.host = "127.0.0.1:%d" % server.server_port
        url = "http://" + server.host + "/"
        print("py-cuff  " + url + "   (Ctrl+C to exit)", flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        if not app.ws.options.get("full"):
            app.ws.start_scan("")
        server.timeout = 2
        while True:
            server.handle_request()
            if app.restart:
                break
            if (not args.no_browser and time.monotonic() - app.last_seen > 150
                    and not app.updating and not app.ws.status.get("active")
                    and not any(j["state"] == "running" for j in app.jobs)):
                break
    if app.restart == "updated":
        # A clean source checkout was fast-forwarded. Reload its Python modules.
        os.execv(sys.executable, [sys.executable, "-E", "-s", str(ROOT / "py_cuff.py"),
                                  "--no-browser", "--port", str(app.port)])


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
