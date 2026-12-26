"""Linux integration checks using real venv layouts and local wheels only."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import discovery
import gpu
import interpreters
import inventory
import operations
import project_sync
import runtime_upgrade
from test_project_sync import UvFixture


@unittest.skipUnless(sys.platform == "linux", "Linux layout")
class LinuxTests(UvFixture):
    def test_symlinks_modes_and_checkpoint(self):
        import changes
        result = project_sync.prepare(self.project, checkpoint=True)
        self.assertTrue(Path(result["python"]).is_symlink())
        changes.manage(self.project, "commit")
        tool = self.local / "bin/check-mode"
        tool.write_text("#!/bin/sh\necho restored\n")
        tool.chmod(0o751)
        changes.manage(self.project, "begin")
        tool.unlink()
        changes.manage(self.project, "rollback", apply=True)
        self.assertEqual(tool.stat().st_mode & 0o777, 0o751)
        self.assertEqual(subprocess.check_output([tool]).strip(), b"restored")
        self.assertTrue((self.local/"bin/python").is_symlink())
        self.assertEqual(inventory.shared_source(self.local), self.shared)
        self.assertEqual(subprocess.check_output([result["python"], "-c",
                         "import common;print(common.version)"]).strip(), b"1.0")

    def test_unknown_link_rejected_before_backup(self):
        import changes
        project_sync.prepare(self.project)
        (self.local/"bin/extra").symlink_to(self.shared/"bin/python")
        with self.assertRaises(ValueError):
            changes.manage(self.project, "begin")
        self.assertFalse(changes.has_checkpoint(self.local))

    def test_interpreter_usage_includes_bin(self):
        from workspace import Workspace
        env = inventory.describe(sys.base_prefix)
        ws = Workspace()
        paths = [r["path"] for r in interpreters.usage(ws, env)["environments"]]
        self.assertIn(str(self.shared), paths)
        with self.assertRaises(ValueError):
            operations.build(env, {"action":"install", "source":"pip", "name":"example"})

    def test_native_gpu_plan(self):
        info = runtime_upgrade.plan()
        self.assertTrue(info["executable"].endswith("/bin/python"))
        self.assertIn("manylinux_", info["wheel"])
        self.assertNotIn("win_amd64", info["wheel"])
        self.assertTrue(gpu.session_env(inventory.describe(self.shared), "")["PATH"]
                        .startswith(str(self.shared/"bin")+":"))

    def test_foreign_project_is_left_alone(self):
        (self.local/"Scripts").mkdir(parents=True)
        (self.local/"Scripts/python.exe").touch()
        (self.local/"pyvenv.cfg").write_text("version = 3.12\n")
        with self.assertRaises(ValueError):
            project_sync.prepare(self.project, checkpoint=True)
        self.assertFalse((self.local/"bin").exists())


@unittest.skipUnless(sys.platform == "linux" and operations.tool_path("uv", {}), "Linux with uv")
class LinuxInstall(unittest.TestCase):
    def test_isolated_install_run_and_remove(self):
        with tempfile.TemporaryDirectory(prefix="py-cuff linux ") as tmp:
            root = Path(tmp)
            project = root/"實驗"
            project.mkdir()
            env = dict(os.environ, HOME=tmp, XDG_DATA_HOME=str(root/"data"),
                       XDG_STATE_HOME=str(root/"state"), UV_CACHE_DIR=str(root/"cache"),
                       UV_OFFLINE="1", UV_NO_INDEX="1", PATH=str(root/".local/bin")+":"+os.environ["PATH"])
            def run(*args, stdin=""):
                return subprocess.check_output(args, cwd=project, env=env, text=True, input=stdin, timeout=90)
            # Test the launcher without requiring network access to bootstrap optional dependencies.
            probe = subprocess.run([sys.executable,"-I","-c","import packaging,send2trash"],
                                   stderr=subprocess.DEVNULL)
            if probe.returncode:
                self.skipTest("Install packaging and send2trash in the test interpreter")
            run(sys.executable, discovery.ROOT/"install.py")
            self.assertIn("py-cuff",run("py-cuff","--version"))
            self.assertEqual(run("py-cuff","sandbox","run","-c","print(21)").strip(),"21")
            self.assertFalse((project/".venv").exists())
            data = json.loads(run("py-cuff","--json"))
            self.assertEqual(Path(data["python"]), project/".venv/bin/python")
            self.assertEqual(data["checkpoint"]["state"],"created")
            state = root/"state/py-cuff"
            self.assertTrue((state/"options.json").is_file())
            (state/"update-settings.json").write_text('{"auto":false}')
            self.assertIn("py-cuff",run("py-cuff-tui",stdin="q\n"))
            self.assertIn("commands", json.loads(run("py-cuff","doctor","--json")))
            run("py-cuff","uninstall")
            self.assertFalse((root/".local/bin/py-cuff").exists())
            self.assertTrue((state/"options.json").is_file())
