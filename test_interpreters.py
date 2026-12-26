"""Offline removal tests. Never invoke an uninstaller on a real installation."""
from layout import BIN, WINDOWS, VENV_PY, site_dir
import contextlib
import io
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch

import discovery
import interpreters
import inventory
import records
import workspace
from py_cuff import App


class InterpreterTests(unittest.TestCase):
    def setUp(self):
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.root = Path(self.stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        self.stack.enter_context(patch.object(discovery, "CACHE", self.root/"state"))
        self.stack.enter_context(patch.object(workspace, "candidates", return_value=[]))
        self.stack.enter_context(patch.object(workspace, "globals_dirs", return_value=[]))
        self.stack.enter_context(patch.object(inventory, "windows_version", return_value="3.10.8"))
        self.stack.enter_context(patch.object(interpreters, "children", return_value=[]))
        self.stack.enter_context(patch.object(interpreters, "ROAM", self.root/"Roaming"))
        self.stack.enter_context(patch.object(interpreters, "LOCAL", self.root/"Local"))
        self.stack.enter_context(patch.object(interpreters, "_windows_codes", return_value=set()))
        self.stack.enter_context(patch.dict(os.environ, {"VIRTUAL_ENV":"", "UV_PYTHON_INSTALL_DIR":""}))
        self.app = App()
        self.ws = self.app.ws
        self.p = self.root / "研究 A"
        self.p.mkdir()
        self.ws.known.add(str(self.p))
        self.uvdir = self.root/"Roaming/uv/python"/("cpython-3.10.8-windows-x86_64-none" if WINDOWS else "cpython-3.10.8-linux-x86_64-gnu")
        self.managed = self.python(self.uvdir)
        self.exe = self.uvdir/("python.exe" if WINDOWS else VENV_PY)
        self.tool = self.root/"tools"/("uv.exe" if WINDOWS else "uv")
        self.tool.parent.mkdir()
        self.tool.touch()
        self.ws.options["tools"] = {"uv":str(self.tool)}

    def python(self, path):
        (site_dir(path) / "demo-1.0.dist-info").mkdir(parents=True)
        (site_dir(path).parent/"os.py").touch()
        if WINDOWS:
            (path/"python.exe").touch()
        else:
            (path/BIN).mkdir()
            (path/VENV_PY).touch(mode=0o755)
        self.ws.known.add(str(path))
        self.ws.refresh()
        return self.ws.environment(inventory.environment_id(path))

    def venv(self, path, cfg, indexed=True):
        (path/BIN).mkdir(parents=True)
        (path/VENV_PY).touch(mode=0o755)
        (path/"pyvenv.cfg").write_text(cfg+"\nversion = 3.10.8\n", encoding="utf-8")
        if indexed:
            self.ws.known.add(str(path))
            self.ws.refresh()
        return inventory.environment_id(path)

    def preview(self, target=None):
        return interpreters.preview(self.ws, target or self.managed["id"])

    def test_match_path_not_just_version(self):
        other = self.python(self.root/"Other"/self.uvdir.name)
        self.venv(self.p/".venv", "home = "+other["path"])
        with self.assertRaises(ValueError):
            self.preview("3.10.8")
        self.assertFalse(self.preview()["environments"])
        self.assertEqual(len(self.preview(other["exe"])["environments"]),1)
        self.assertTrue(self.preview(other["id"])["blocked"])

    def test_transitive_and_related_projects(self):
        first = self.p/".venv"
        self.venv(first, "base-executable = "+str(self.exe))
        second = self.root/"next/venv"
        second_id = self.venv(second, "home = "+str(first/BIN))
        self.ws.options["profiles"] = [{"id":second_id, "path":str(self.p)}]
        report = self.preview()
        self.assertEqual(sorted(x["depth"] for x in report["environments"]),[1,2])
        self.assertEqual(report["projects"],[str(self.p)])
        self.assertTrue(report["blocked"])

    def test_unindexed_new_venv_blocks_stale_preview(self):
        before = self.preview()
        self.assertFalse(before["blocked"])
        self.venv(self.p/".venv", "home = "+str(self.uvdir), indexed=False)
        with patch("interpreters.subprocess.run") as run, self.assertRaises(ValueError):
            interpreters.remove(self.ws,dict(before,confirmation=str(self.exe)))
        run.assert_not_called()
        self.assertEqual(len(self.preview()["environments"]),1)

    def test_pins_are_advisory_but_links_and_unknown_bases_block(self):
        (self.p/".python-version").write_text("3.10\n")
        report = self.preview()
        self.assertEqual(report["pins"], [str(self.p/".python-version")])
        self.assertFalse(report["blocked"])
        self.ws.options["profiles"] = [dict(id=self.managed["id"],path=str(self.p))]
        self.assertTrue(self.preview()["blocked"])
        self.ws.options["profiles"] = []
        self.venv(self.p/"env", "implementation = CPython")
        self.assertTrue(self.preview()["uncertain"])
        self.assertTrue(self.preview()["blocked"])

    def test_protected_embedded_and_active(self):
        embedded = self.python(self.root/"vendor/python")
        self.assertFalse(self.preview(embedded["id"])["cmd"])
        with patch.object(interpreters.sys, "base_prefix", str(self.uvdir)):
            self.assertTrue(self.preview()["blocked"])
        self.ws.options["shared"] = self.managed["id"]
        self.assertTrue(self.preview()["blocked"])

    @unittest.skipUnless(WINDOWS, "WinGet")
    def test_winget_requires_a_unique_code(self):
        target = self.python(self.root/"Python310")
        winget = self.root/"Local/Microsoft/WindowsApps/winget.exe"
        winget.parent.mkdir(parents=True)
        winget.touch()
        with patch.object(interpreters,"_windows_codes",return_value={"one","two"}):
            self.assertFalse(self.preview(target["id"])["cmd"])
        with patch.object(interpreters,"_windows_codes",return_value={"unique-guid"}):
            report = self.preview(target["id"])
            self.assertEqual(report["manager"],"WinGet")
            self.assertIn("--product-code unique-guid --exact",report["cmd"])

    def test_remove_mock_requires_snapshot_exact_command_and_success(self):
        report = self.preview()
        data = dict(report,confirmation=report["exe"])
        with patch("interpreters.subprocess.run") as run:
            with self.assertRaises(ValueError):
                interpreters.remove(self.ws,dict(data,confirmation="3.10"))
            with patch.object(records, "record",return_value=None), self.assertRaises(ValueError):
                interpreters.remove(self.ws,data)
            run.assert_not_called()
            run.return_value = subprocess.CompletedProcess([],0,stdout="")
            with self.assertRaises(ValueError):
                interpreters.remove(self.ws,data,lambda s:None)
            def pretend(argv, **kwargs):
                self.assertFalse(kwargs["shell"])
                self.assertEqual(argv[-2:],[str(self.uvdir.parent),self.uvdir.name])
                self.assertNotIn("--all",argv)
                saved = records.record(discovery.load("records.json",[])[0]["key"])
                self.assertEqual(saved["environment"], str(self.uvdir))
                # Rename a synthetic fixture. Never execute an OS uninstaller.
                self.uvdir.rename(self.root/"retired")
                return subprocess.CompletedProcess(argv,0,stdout="ok")
            run.side_effect = pretend
            interpreters.remove(self.ws,data,lambda s:None)
            self.assertTrue((self.root/"retired"/("python.exe" if WINDOWS else VENV_PY)).is_file())
            self.assertFalse(any(e["id"]==report["id"] for e in self.ws.data["envs"]))

    def test_cli_cancellation_and_gui_preview_do_not_remove(self):
        data = {"action":"python-remove","id":self.managed["id"]}
        with patch("interpreters.subprocess.run") as run, patch("builtins.input",return_value=""):
            report = self.app.api("preview",data)
            with contextlib.redirect_stdout(io.StringIO()) as text:
                interpreters.interactive_remove(self.ws,report)
            self.assertIn(str(self.exe),text.getvalue())
            with self.assertRaises(ValueError):
                self.app.api("run",data)
            run.assert_not_called()
