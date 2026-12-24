import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

import changes
import discovery
import inventory
import launcher
import project_sync
from test_project_sync import UvFixture


class ChangeTests(UvFixture):
    def command_json(self, *args):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            launcher.dispatch(["--project", str(self.project), "--json", *args])
        return json.loads(buf.getvalue())

    def install(self, *specs):
        self.command("pip", "install", "--python", self.local/"Scripts/python.exe", *specs)

    def test_offline_roundtrip(self):
        self.command_json("init")
        self.install("privatepkg")
        self.command_json("commit")
        path = self.project / "requirements.txt"
        path.write_text("privatepkg\n")
        first = self.command_json("begin", "--label", "Codex")
        self.assertTrue(first["active"])
        self.command("pip", "uninstall", "--python", self.local/"Scripts/python.exe", "privatepkg")
        self.install("common==2.0")
        path.write_text("common==2.0\n")
        delta = self.command_json("diff")
        self.assertEqual(delta["files"], ["requirements.txt"])
        self.assertEqual([(x["name"],x["before"],x["after"]) for x in delta["packages"]],
                         [("common","1.0","2.0"),("privatepkg","1.0",None)])
        self.assertTrue(delta["packages"][0]["from_shared"])
        preview = self.command_json("rollback")
        self.assertTrue(preview["active"])
        self.assertEqual([(p["before"],p["after"]) for p in preview["packages"]],
                         [("2.0","1.0"),(None,"1.0")])
        self.assertEqual(preview["bytes_delta"], -delta["bytes_delta"])
        self.assertTrue((self.site/"common.py").exists())
        with patch("subprocess.run",side_effect=AssertionError("Unexpected reinstall")):
            self.assertFalse(self.command_json("rollback", "--apply")["active"])
        self.assertFalse((self.site/"common.py").exists())
        self.assertEqual(path.read_text(), "common==2.0\n")
        self.assertTrue((self.site/"privatepkg.py").is_file())
        subprocess.run([self.local/"Scripts/python.exe", "-I", "-B", "-c",
                        "import common,privatepkg;assert common.version=='1.0'"], check=True)
        events = self.command_json("history")["events"]
        self.assertEqual(events[0]["action"], "rollback")
        self.assertEqual(events[1]["action"], "external")
        self.assertEqual(events[1]["label"], "Codex")
        self.assertFalse(list((discovery.CACHE/"changes").glob("*.zip")))

    def test_first_session_commit(self):
        (self.project/"requirements.txt").write_text("privatepkg\n")
        self.command_json("begin", "--label", "work")
        self.assertFalse((self.site/"privatepkg.py").exists())
        with self.assertRaises(ValueError):
            self.command_json("begin")
        reused = self.command_json("sync")["checkpoint"]
        self.assertEqual((reused["state"],reused["label"],reused["automatic"]), ("reused","work",False))
        self.assertEqual(self.command_json("diff")["packages"][0]["name"], "privatepkg")
        self.assertFalse(self.command_json("commit")["active"])
        self.assertTrue((self.site/"privatepkg.py").exists())
        self.assertFalse(list((discovery.CACHE/"changes").glob("*.zip")))
        self.assertEqual(self.command_json("history","--all")["events"][1]["action"],"sync")
        with self.assertRaises(ValueError):
            self.command_json("rollback","--apply")

    def test_run_and_sandbox_history(self):
        self.command_json("begin")
        for cmd in [["run", "-c", "import subprocess;subprocess.run(['uv','pip','install','privatepkg'],check=True)"],
                    ["sandbox","run","--with","common==2.0","-c","import sys;sys.exit(7)"]]:
            with self.assertRaises(SystemExit) as done:
                launcher.dispatch(["--project", str(self.project), *cmd])
            self.assertEqual(done.exception.code, 7 if cmd[0]=="sandbox" else 0)
        log = self.command_json("history")["events"]
        self.assertEqual([e["action"] for e in log], ["sandbox run","sandbox --with","run","begin"])
        self.assertEqual(log[0]["exit_code"], 7)
        self.assertEqual(log[1]["packages"][0]["after"], "2.0")
        self.assertEqual([r["name"] for r in self.command_json("diff")["packages"]], ["privatepkg"])
        self.assertNotIn("subprocess", json.dumps(log))

    def test_bad_backup_or_changed_directory(self):
        self.command_json("begin")
        self.install("privatepkg")
        backup = next((discovery.CACHE/"changes").glob("*.zip"))
        backup.write_bytes(b"damaged")
        with self.assertRaises(ValueError):
            self.command_json("rollback", "--apply")
        self.assertTrue((self.site/"privatepkg.py").is_file())
        self.local.rename(self.project/"previous")
        project_sync.prepare(self.project)
        with self.assertRaisesRegex(ValueError, "替換"):
            self.command_json("rollback","--apply")
        self.assertTrue(backup.exists())

    def test_failure_during_swap_keeps_old_and_checkpoint(self):
        self.command_json("begin")
        self.install("privatepkg")
        original = Path.rename
        def fail(src, dest):
            if src.name == "new":
                raise PermissionError("locked")
            return original(src,dest)
        with patch.object(Path,"rename",fail), self.assertRaises(PermissionError):
            self.command_json("rollback","--apply")
        self.assertTrue((self.site/"privatepkg.py").is_file())
        self.assertTrue(changes.has_checkpoint(self.local))
        self.command_json("rollback","--apply")
        self.assertFalse((self.site/"privatepkg.py").exists())

    def test_protected_or_shared_drift(self):
        self.command_json("begin")
        self.command("pip","install","--python",self.shared/"Scripts/python.exe","common==2.0")
        self.assertTrue(self.command_json("diff")["shared_changed"])
        with self.assertRaises(ValueError):
            self.command_json("rollback","--apply")
        opts = discovery.load("options.json", {})
        with self.assertRaisesRegex(ValueError, "共用套件已變更"):
            self.command_json("init")
        opts["shared"] = inventory.environment_id(self.local)
        discovery.save("options.json",opts)
        with self.assertRaisesRegex(ValueError, "受保護"):
            self.command_json("rollback","--apply")

    def test_history_without_checkpoint_and_cleanup_protection(self):
        from py_cuff import App
        import cleanup, purge
        self.command_json("init")
        self.command_json("commit")
        self.install("privatepkg")
        report = self.command_json("diff")
        self.assertEqual(report["previous"], "external")
        self.assertEqual(report["packages"][0]["name"], "privatepkg")
        app = App()
        self.assertEqual(app.api("changes", {})[0]["action"], "external")
        self.command_json("begin")
        env = next(e for e in app.ws.data["envs"] if Path(e["path"]) == self.local)
        with self.assertRaisesRegex(ValueError, "檢查點"):
            purge._validate(app.ws, str(self.local))
        with self.assertRaisesRegex(ValueError, "檢查點"):
            cleanup._plan(app.ws, env)

    def test_bare_command_before_sync_reuse_then_rollback(self):
        req = self.project / "requirements.txt"
        req.write_text("privatepkg\ncommon==2.0\n")
        first = self.command_json()["checkpoint"]
        self.assertTrue(first["automatic"])
        self.assertEqual(first["state"], "created")
        self.assertTrue((self.site/"privatepkg.py").is_file())
        self.assertEqual(self.command_json("diff")["counts"], dict(added=1, changed=1, removed=0))
        with patch.object(changes, "_backup", side_effect=AssertionError("replaced baseline")):
            for cmd in ([], ["init"], ["sync"]):
                point = self.command_json(*cmd)["checkpoint"]
                self.assertEqual((point["state"],point["session"]), ("reused",first["session"]))
        self.assertEqual(len(list((discovery.CACHE/"changes").glob("*.zip"))), 1)
        events = self.command_json("history")["events"]
        self.assertEqual([e["action"] for e in events], ["init", "auto-begin"])
        self.assertEqual(events[0]["packages"][0]["before"], "1.0")
        self.command_json("rollback","--apply")
        self.assertFalse((self.site/"privatepkg.py").exists())
        self.assertFalse((self.site/"common.py").exists())
        self.assertTrue((self.site/"common-1.0.dist-info/py-cuff.shared").is_file())
        req.write_text("")
        second = self.command_json()["checkpoint"]
        self.assertNotEqual(first["session"], second["session"])
        self.command_json("commit")
        third = self.command_json()["checkpoint"]
        self.assertNotEqual(second["session"], third["session"])

    def test_backup_error_stops_install_and_missing_archive_is_not_replaced(self):
        (self.project/"requirements.txt").write_text("privatepkg\n")
        with patch.object(changes,"_backup",side_effect=OSError("disk full")), \
                patch.object(project_sync,"_install") as install:
            with self.assertRaises(OSError):
                self.command_json()
            install.assert_not_called()
        self.assertFalse((self.site/"privatepkg.py").exists())
        self.command_json()
        next((discovery.CACHE/"changes").glob("*.zip")).unlink()
        with self.assertRaisesRegex(ValueError, "備份驗證失敗"):
            self.command_json()
        self.assertTrue(changes.has_checkpoint(self.local))

    def test_failed_first_install_keeps_checkpoint(self):
        def interrupted(*args):
            self.install("privatepkg")
            raise subprocess.CalledProcessError(1, "uv")
        with patch.object(project_sync, "_install", side_effect=interrupted):
            with self.assertRaises(subprocess.CalledProcessError):
                self.command_json()
        self.assertEqual(self.command_json("diff")["packages"][0]["name"],"privatepkg")
        self.command_json("rollback","--apply")
        self.assertFalse((self.site/"privatepkg.py").exists())

    def test_existing_local_venv_and_external_link(self):
        self.command("venv", "--python", sys.executable, self.local)
        self.install("privatepkg")
        result = self.command_json()
        self.assertEqual(result["mode"], "existing")
        self.assertEqual(result["checkpoint"]["state"], "created")
        self.command("pip", "uninstall", "--python", self.local/"Scripts/python.exe", "privatepkg")
        self.command_json("rollback","--apply")
        self.assertTrue((self.site/"privatepkg.py").is_file())
        opts = discovery.load("options.json", {})
        opts["profiles"] = [dict(path=str(self.project),id=opts["shared"],toolkit="")]
        discovery.save("options.json",opts)
        self.assertEqual(self.command_json()["checkpoint"]["state"], "skipped")
        self.assertFalse(changes.has_checkpoint(self.local))

    def test_run_auto_checkpoint_and_sandbox_does_not_start_one(self):
        for mode in ("sandbox", "run"):
            with self.assertRaises(SystemExit) as done:
                launcher.dispatch(["--project",str(self.project),*([mode] if mode=="sandbox" else []),
                                   "run","-c","pass"])
            self.assertEqual(done.exception.code,0)
            self.assertEqual(changes.has_checkpoint(self.local),mode=="run")
