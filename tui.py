"""py-cuff terminal interface. Uses the same local application without HTTP."""
import os
from pathlib import Path
import sys
import time
import updates
from datetime import datetime

from language import translate
from py_cuff import App


class Terminal:
    def __init__(self):
        self.app = App()
        self.api = self.app.api
        self.ws = self.app.ws
        self.en = self.ws.options.get("lang") == "en"
        if os.name == "nt" and sys.stdout.isatty():
            os.system("")

    def t(self, zh, en=None):
        return (en or translate(zh)) if self.en else zh

    def title(self, label):
        line = "  py-cuff   /   " + self.t(label) + "   "
        print(("\033[2J\033[H\033[1;30;106m" + line + "\033[0m") if sys.stdout.isatty() else line)
        print("─" * 62)

    def choose(self, label, items, display=str):
        query, page = "", 0
        while True:
            matches = [(x, display(x)) for x in items if query in display(x).lower()]
            visible = matches[page:page+12]
            self.title(label)
            for i, (_, text) in enumerate(visible, 1):
                print(f" {i:2}  {text}")
            print(f"\n {min(page+1,len(matches))}–{page+len(visible)} / {len(matches)}")
            print(self.t(" [N/P] 翻頁  [/文字] 搜尋  [Enter] 返回", " [N/P] Page  [/text] Search  [Enter] Back"))
            key = input(" › ").strip().lower()
            if not key:
                return
            if key.startswith("/"):
                query, page = key[1:], 0
            elif key == "n" and page+12 < len(matches):
                page += 12
            elif key == "p":
                page = max(0, page-12)
            elif key.isdigit() and 1 <= int(key) <= len(visible):
                return visible[int(key)-1][0]

    def confirm(self, zh="確定", en="Continue"):
        return input(self.t(zh, en) + " [y/N] ").strip().lower() == "y"

    def wait(self):
        input(self.t("\n按 Enter 返回 ", "\nPress Enter to return "))

    def command(self, e, action, **kwargs):
        data = dict(id=e["id"], action=action, **kwargs)
        plan = self.api("preview", data)
        if action == "shared":
            print(plan["specs"])
            for x in plan["issues"]:
                print(x["path"], self.t("、".join(x["reasons"])))
            print(self.t("請核對私人套件。uv 將查詢套件名稱並下載檔案。",
                         "Review private names. uv will query indexes and download packages."))
        print(e["path"], plan["cmd"], sep="\n")
        for p in self.ws.options.get("profiles", []):
            if p["id"] == e["id"]:
                print("  →", p["path"])
        if not self.confirm("執行指令", "Run command"):
            return
        job = self.api("run", dict(**data, **plan))
        last = ""
        while job["state"] == "running":
            log = job["log"]
            if log != last:
                print(log[len(last):] if log.startswith(last) else log[-500:], end="")
                last = log
            time.sleep(.3)
        print(job["log"][len(last):], job["state"])
        if "download" in job:
            path = input(self.t("另存新檔（留空略過） ", "Save as new file (blank skips) "))
            if path:
                with Path(path).open("x", encoding="utf-8") as f:
                    f.write(job["download"])
        self.wait()

    def toolkit(self):
        kits = [k for k in self.api("gpu", {})["kits"] if k["compiler"]]
        k = self.choose("CUDA Toolkit", ["PATH"] + [k["path"] for k in kits])
        return "" if k == "PATH" else k

    def pick_env(self, base=False):
        return self.choose("專案與環境", [e for e in self.ws.data["envs"] if not base or e["kind"] != "venv"],
                           lambda e:f"{e['tool']:7} {e['version']:9} {e['name']}  {e['path']} {self.t(e['issue'])}")

    def compare(self, source, target):
        report = self.api("compare", dict(**source, target=target))
        for k in ("old", "new"):
            r = report[k]
            print(k, "Python", r["python"], "torch", r["torch"] or "—", r["backend"])
        print(" · ".join(report["warnings"]))
        for row in report["changes"]:
            print("◆" if row["ai"] else " ", row["name"], row["before"] or "—", "→", row["after"] or "—")
        print(len(report["changes"]), self.t("項"))

    def switch(self, p):
        shared = self.ws.options.get("shared")
        if not shared:
            raise ValueError("請先建立共用超集合。")
        self.compare({"id":p["id"]}, shared)
        if self.confirm("確認切換", "Confirm switch"):
            self.api("useShared", dict(**p, reviewed=True))

    def manage(self):
        e = self.pick_env()
        if not e:
            return
        while True:
            self.title(e["name"])
            print(e["exe"], *e["files"], sep="\n")
            print(self.t("\n [1] 套件管理  [2] 安裝套件  [3] 檢查相依性  [4] 匯出依賴\n [5] 開啟終端機  [6] 儲存快照  [7] 連結專案  [8] 切換至超集合\n [9] 清理舊環境  [F] 開啟資料夾  [B] 安裝 pip",
                         "\n [1] Packages  [2] Install  [3] Check  [4] Export\n [5] Terminal  [6] Snapshot  [7] Link project  [8] Use shared\n [9] Retire old venv  [F] Open folder  [B] Install pip"))
            print(self.t(" [X] 比較環境  [M] 尋找可沿用環境", " [X] Compare environments  [M] Find reusable environments"))
            if e["uvProject"]:
                print(self.t(" [S] 依鎖定檔同步  [A] 加入依賴  [D] 移除依賴",
                             " [S] Sync locked  [A] Add dependency  [D] Remove dependency"))
            k = input(" › ").lower()
            if not k:
                break
            data = dict(id=e["id"])
            if k == "x":
                target = self.pick_env()
                if target:
                    self.compare(data, target["id"])
                    self.wait()
            elif k == "m":
                matches = self.api("reuse", data)
                if not matches:
                    print(self.t("沒有找到符合條件的現有環境。"))
                    self.wait()
                    continue
                choice = self.choose("尋找可沿用環境", matches, lambda r:self.ws.environment(r["id"])["path"])
                if choice:
                    self.compare(data, choice["id"])
                    print(e["project"])
                    if self.confirm("沿用此環境", "Link this project to the selected environment"):
                        existing = next((p for p in self.ws.options.get("profiles", []) if p["path"] == e["project"]), {})
                        self.api("profile", dict(path=e["project"], id=choice["id"], toolkit=existing.get("toolkit","")))
            elif k == "1":
                item = self.choose("套件管理", self.api("packages", data),
                                   lambda p:f"{p['source']:7} {p['name']}  {p['version']}")
                if item:
                    opt = input(self.t("[U] 更新  [R] 移除 ", "[U] Upgrade  [R] Remove ")).lower()
                    if opt in ("u", "r"):
                        self.command(e, "upgrade" if opt == "u" else "remove",
                                     name=item["name"], source=item["source"])
            elif k == "2":
                name = input(self.t("套件名稱 "))
                version = input(self.t("版本（選填） "))
                source = "conda" if e["kind"] == "conda" and self.confirm("使用 Conda", "Use Conda") else "pip"
                self.command(e, "install", name=name, version=version, source=source)
            elif k in ("3", "4", "b"):
                self.command(e, {"3":"check", "4":"export", "b":"bootstrap"}[k])
            elif k == "5":
                kit = self.toolkit()
                if kit is not None:
                    self.api("terminal", dict(**data, toolkit=kit))
            elif k == "6":
                self.api("snapshot", data)
                print(self.t("已完成"))
                self.wait()
            elif k in ("7", "8"):
                path = input(self.t("專案資料夾", "Project folder") + f" [{e['project']}] ") or e["project"]
                kit = self.toolkit()
                if kit is not None and self.confirm():
                    profile = dict(**data, path=path, toolkit=kit)
                    if k == "8":
                        self.switch(profile)
                    else:
                        self.api("profile", profile)
            elif k == "9":
                row = next((r for r in self.api("retirePreview", {}) if r["id"] == e["id"]), None)
                if not row or row["reason"]:
                    raise ValueError(row["reason"] if row else "只支援已轉移的專案 .venv 或 venv。")
                print(self.t("保留的環境"), row["target"])
                print(self.t("要回收的環境"), e["path"])
                print(self.t("回收前會保存並核對原環境的版本清單。整個舊目錄都會移走，快照無法還原檔案。請先完成測試並關閉使用舊環境的程式。"))
                if self.confirm("我已改用保留的環境完成測試並備份資料", "Backed up and tested with the replacement"):
                    self.api("retire", dict(**data, token=row["token"], tested=True, confirmation=input(self.t("輸入要回收的環境完整路徑 "))))
                    return
            elif k == "f":
                self.api("folder", {"path":e["path"]})
            elif e["uvProject"] and k in ("a", "d", "s"):
                self.command(e, {"a":"add", "d":"drop", "s":"sync"}[k],
                             name=input(self.t("套件名稱 ")) if k != "s" else "")

    def handle(self, key):
        if key == "l":
            self.en = self.api("language", {"lang":"zh" if self.en else "en"}) == "en"
        elif key == "1":
            self.manage()
        elif key == "2":
            f = self.choose("設定檔", self.ws.data["configs"], lambda f:f["path"])
            if f and self.confirm("用記事本編輯", "Edit in Notepad"):
                self.api("edit", f)
        elif key == "3":
            from diagnostics import display
            display(self.api("doctor", {}), self.t)
            self.wait()
            s = self.ws.snapshot()
            print(s["resolved"], s["variables"])
            for p in s["paths"]:
                print(p["order"], p["path"], *p["commands"], self.t(p["issue"]), "*" if p["duplicate"] else "")
            if self.confirm("指定工具路徑", "Change tool paths"):
                self.api("tools", {k:input(k+(".exe > " if os.name=="nt" else " > ")) for k in ["uv","conda"]})
        elif key == "4":
            gpu = self.api("gpu", {})
            print(gpu["gpus"], "CUDA", gpu["driverCuda"])
            for k in gpu["kits"]:
                print("*" if k["active"] else " ", k["path"], "nvcc" if k["compiler"] else "—")
            for x in gpu["libraries"]:
                print(self.ws.environment(x["id"])["name"], x["torchCuda"],
                      ", ".join(p["name"]+" "+p["version"] for p in x["libs"]))
            self.wait()
        elif key == "5":
            g = self.choose("重複套件", self.api("duplicates", {}), lambda g:f"{g['name']} {g['version']} ×{len(g['copies'])}")
            if g:
                verify = self.confirm("驗證內容", "Verify independent files with SHA-256")
                report = self.api("audit", dict(**g, verify=verify))
                print(self.t("已共用"), f"{report['shared']/1048576:.2f} MiB")
                if verify:
                    print(self.t("已驗證重複"), f"{report['verified']/1048576:.2f} MiB")
                for row in report["rows"]:
                    print(self.ws.environment(row["id"])["path"], f"{row['size']/1048576:.2f} MiB", self.t("含硬連結"), f"{row['linked']/1048576:.2f} MiB")
                self.wait()
        elif key == "6":
            r = self.choose("環境快照", self.api("records", {}), lambda r:f"{datetime.fromtimestamp(r['time'])} {r['name']} {r['path']}")
            if r:
                record = self.api("record", r)
                print(r["exe"], r["toolkit"])
                for p in record["packages"]:
                    print(p["source"], p["name"], p["version"])
                if self.confirm("比較環境", "Compare with an environment"):
                    target = self.pick_env()
                    if target:
                        self.compare({"key":r["key"]}, target["id"])
                if self.confirm("切回原環境", "Restore original project link"):
                    self.api("restore", r)
        elif key == "7":
            e = self.pick_env(True)
            if e:
                runtimes = self.api("union", {})["runtimes"]
                for n, r in enumerate(runtimes, 1):
                    print(f"{n:2}  {r['python']:8} {r['torch']:14} {r['backend']:6}", self.ws.environment(r["id"])["path"], r["lock"])
                choice = input(self.t("來源編號用逗號分隔，T 僅 PyTorch，留空全部 ", "Source numbers separated by commas, T for PyTorch, blank for all ")).strip()
                ids = None
                if choice.lower() == "t":
                    ids = [r["id"] for r in runtimes if r["torch"]]
                elif choice:
                    numbers = {int(v.strip()) for v in choice.split(",")}
                    if not numbers or min(numbers)<1 or max(numbers)>len(runtimes):
                        raise ValueError("請選擇來源環境。")
                    ids = [runtimes[n-1]["id"] for n in sorted(numbers)]
                backend = input(self.t("PyTorch 來源", "PyTorch backend") + " [auto / cpu / cu128 / uv default = Enter] ").strip()
                local = self.confirm("工具目錄 · 同磁碟快取", "Store the shared environment and uv cache together under py-cuff")
                rules = input(self.t("衝突規則，以逗號分隔。留空使用最新版 ", "Optional overrides, e.g. numpy==1.26.4,-torch. Blank for latest "))
                self.command(e, "shared", selected=ids, backend=backend, local=local, rules=rules.replace(",", "\n"))
        elif key == "8":
            p = self.choose("已連結專案", self.ws.options.get("profiles", []), lambda p:p["path"]+"  "+p["toolkit"])
            if p:
                k = input(self.t("[T] 終端機  [S] 切換至超集合  [U] 解除連結 ", "[T] Terminal  [S] Use shared  [U] Unlink ")).lower()
                if k == "t":
                    self.api("terminal", dict(**p, project=p["path"]))
                elif k in ("s","u") and self.confirm():
                    if k == "s":
                        self.switch(p)
                    else:
                        self.api("unlink", p)
        elif key == "9":
            path = input(self.t("留空掃描所有本機固定磁碟 "))
            self.api("scan", {"path":path})
            try:
                while self.ws.status["active"]:
                    print("\r", self.ws.status["folders"], self.t("個目錄"), "  Ctrl+C ", end="", flush=True)
                    time.sleep(.5)
            except KeyboardInterrupt:
                self.api("stop", {})
            print(self.ws.status)
            self.wait()
        elif key == "c":
            kind = self.choose("建立環境", ["uv", "venv", "conda"])
            if kind:
                e = self.pick_env()
                if e:
                    target = input(self.t("新環境的完整路徑 "))
                    self.command(e, "create", kind=kind, target=target,
                                 version=input("Python [3.12] ") or "3.12" if kind=="conda" else "")
        elif key == "r":
            self.ws.refresh()
        elif key == "p":
            import interpreters
            self.ws.refresh()
            env = self.choose("Python 安裝版本", [e for e in self.ws.data["envs"] if e["kind"]=="system"],
                              lambda e: f"{e['version']:10}  {e['exe']}")
            if env:
                report = interpreters.preview(self.ws, env["id"])
                if report["blocked"]:
                    interpreters.display(report, self.t)
                else:
                    interpreters.interactive_remove(self.ws, report, self.t)
                self.wait()
        elif key == "v":
            report = updates.report(self.app.checker.running)
            updates.display(report, self.t)
            if "py-cuff" in report["available"]:
                print(self.t("[U] 更新 py-cuff", "[U] Update py-cuff"))
            mode = input(self.t("[R] 立即檢查  [A] 切換自動檢查  Enter 返回 ",
                                "[R] Check now  [A] Toggle automatic checks  Enter to return ")).lower()
            if mode == "u" and "py-cuff" in report["available"]:
                latest = next(r["latest"] for r in report["rows"] if r["name"] == "app")
                result = self.api("self-update", {"version":latest})
                if result["state"] != "current":
                    print(self.t("正在套用更新，請稍後重新開啟 py-cuff。"))
                    raise SystemExit(0)
                return
            if mode == "a":
                updates.set_auto(not updates.auto_enabled())
            elif mode != "r":
                return
            self.app.checker.start(manual=mode == "r")
            while self.app.checker.running:
                time.sleep(.2)
            updates.display(updates.report(), self.t)
            self.wait()
        elif key == "u":
            from runtime_upgrade import plan, verify, upgrade
            for name, value in plan().items():
                print(name, value)
            mode = input(self.t("[V] 驗證 GPU 環境   [I] 並存安裝 GPU 環境  Enter 返回 ",
                                "[V] Verify GPU   [I] Install side by side   Enter to return ")).lower()
            if mode == "v":
                verify(sys.stdout.write)
            elif mode == "i":
                default = self.confirm("作為新專案預設環境", "Use as default for new projects")
                if self.confirm("將下載數 GB，確認安裝", "Download several GB and install"):
                    upgrade(self.ws, sys.stdout.write, default)
            self.wait()
        elif key == "d":
            for item in self.api("retirePreview", {}):
                print(self.ws.environment(item["id"])["path"], self.t(item["reason"] or "可進一步檢查"), item.get("target", ""))
            self.wait()
        elif key == "j":
            import changes
            changes.display({"events":self.api("changes", {})}, self.t)
            for job in self.app.jobs:
                print(self.t(job["name"]), job["state"], job["cmd"], job["log"])
            self.wait()

    def main(self):
        while True:
            self.title("專案與環境")
            self.app.checker.start()
            result = updates.report(self.app.checker.running)
            if result["available"]:
                print(self.t("有新版本"), ", ".join(result["available"]), " [V]")
            print(len(self.ws.data["envs"]), self.t("個環境"), " · ", len(self.ws.data["configs"]), self.t("設定檔"))
            labels = ["專案與環境","設定檔","路徑管理","CUDA 管理","重複套件","環境快照","共用超集合","已連結專案","掃描環境","建立環境","操作紀錄","清理預演"]
            labels.append("升級與驗證")
            labels.append("檢查更新")
            labels.append("Python 安裝版本")
            for k,label in zip("123456789CJDUVP", labels):
                print(f" [{k}]  {self.t(label)}")
            print(self.t("\n [R] 重新整理    [L] English    [Q] 離開", "\n [R] Refresh    [L] 繁體中文    [Q] Quit"))
            key = input(" › ").strip().lower()
            if key == "q":
                break
            try:
                self.handle(key)
            except Exception as exc:
                print(self.t(str(exc) or "環境已失效"))
                self.wait()


if __name__ == "__main__":
    try:
        Terminal().main()
    except (KeyboardInterrupt, EOFError):
        pass
