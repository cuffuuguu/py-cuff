"""PyDeck terminal interface. Uses the same local application without HTTP."""
import os
from pathlib import Path
import sys
import time
from datetime import datetime

from language import translate
from pydeck import App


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
        line = "  PyDeck   /   " + self.t(label) + "   "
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

    def manage(self):
        e = self.pick_env()
        if not e:
            return
        while True:
            self.title(e["name"])
            print(e["exe"], *e["files"], sep="\n")
            print(self.t("\n [1] 套件管理  [2] 安裝套件  [3] 檢查相依性  [4] 匯出依賴\n [5] 開啟終端機  [6] 儲存快照  [7] 連結專案  [8] 切換至超集合\n [9] 清理舊環境  [F] 開啟資料夾  [B] 安裝 pip",
                         "\n [1] Packages  [2] Install  [3] Check  [4] Export\n [5] Terminal  [6] Snapshot  [7] Link project  [8] Use shared\n [9] Retire old venv  [F] Open folder  [B] Install pip"))
            if e["uvProject"]:
                print(self.t(" [S] 依鎖定檔同步  [A] 加入依賴  [D] 移除依賴",
                             " [S] Sync locked  [A] Add dependency  [D] Remove dependency"))
            k = input(" › ").lower()
            if not k:
                break
            data = dict(id=e["id"])
            if k == "1":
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
                    self.api("profile" if k == "7" else "useShared", dict(**data, path=path, toolkit=kit))
            elif k == "9":
                print(self.t("將整個舊環境移至資源回收筒。快照不含檔案。", "Move the whole venv to Recycle Bin. Snapshots contain no files."))
                if self.confirm("我已在共用環境測試專案並備份資料", "Backed up and tested in shared environment"):
                    self.api("retire", dict(**data, tested=True, confirmation=input(self.t("輸入上方完整路徑確認 "))))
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
            s = self.ws.snapshot()
            print(s["resolved"], s["variables"])
            for p in s["paths"]:
                print(p["order"], p["path"], *p["commands"], self.t(p["issue"]), "*" if p["duplicate"] else "")
            if self.confirm("指定工具路徑", "Change tool paths"):
                self.api("tools", {k:input(k+".exe > ") for k in ["uv","conda"]})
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
                for row in self.api("measure", g):
                    print(self.ws.environment(row["id"])["path"], f"{row['size']/1048576:.2f} MiB", self.t("含硬連結"), f"{row['linked']/1048576:.2f} MiB")
                self.wait()
        elif key == "6":
            r = self.choose("環境快照", self.api("records", {}), lambda r:f"{datetime.fromtimestamp(r['time'])} {r['name']} {r['path']}")
            if r:
                record = self.api("record", r)
                print(r["exe"], r["toolkit"])
                for p in record["packages"]:
                    print(p["source"], p["name"], p["version"])
                if self.confirm("切回原環境", "Restore original project link"):
                    self.api("restore", r)
        elif key == "7":
            e = self.pick_env(True)
            if e:
                rules = input(self.t("衝突規則，以逗號分隔。留空使用最新版 ", "Optional overrides, e.g. numpy==1.26.4,-torch. Blank for latest "))
                self.command(e, "shared", rules=rules.replace(",", "\n"))
        elif key == "8":
            p = self.choose("已連結專案", self.ws.options.get("profiles", []), lambda p:p["path"]+"  "+p["toolkit"])
            if p:
                k = input(self.t("[T] 終端機  [S] 切換至超集合  [U] 解除連結 ", "[T] Terminal  [S] Use shared  [U] Unlink ")).lower()
                if k == "t":
                    self.api("terminal", dict(**p, project=p["path"]))
                elif k in ("s","u") and self.confirm():
                    self.api("useShared" if k == "s" else "unlink", p)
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
        elif key == "j":
            for job in self.app.jobs:
                print(self.t(job["name"]), job["state"], job["cmd"], job["log"])
            self.wait()

    def main(self):
        while True:
            self.title("專案與環境")
            print(len(self.ws.data["envs"]), self.t("個環境"), " · ", len(self.ws.data["configs"]), self.t("設定檔"))
            labels = ["專案與環境","設定檔","路徑管理","CUDA 管理","重複套件","環境快照","共用超集合","已連結專案","掃描環境","建立環境","操作紀錄"]
            for k,label in zip("123456789CJ", labels):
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
