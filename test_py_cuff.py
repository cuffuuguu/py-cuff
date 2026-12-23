import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import cleanup
import compatibility
import discovery
import inventory
import operations
import records
import research
import diagnostics
import install
import project_context
import shared_env
import storage
import workspace
from py_cuff import App
from language import translate


class Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        cache = patch.object(discovery, "CACHE", self.root / ".py-cuff")
        cache.start()
        self.addCleanup(cache.stop)
        self.p = self.root / "中文 project"
        self.a = self.make(self.p / ".venv")
        self.b = self.make(self.root / "second" / "env")
        self.ws = workspace.Workspace.__new__(workspace.Workspace)
        self.ws.options = {"tools": {}, "pins":[]}
        self.ws.data = workspace.collect([self.a, self.b])
        self.ws.environment = lambda ident: next(e for e in self.ws.data["envs"] if e["id"] == ident)
        self.e = next(e for e in self.ws.data["envs"] if Path(e["path"]) == self.a)

    def make(self, path):
        (path / "Scripts").mkdir(parents=True)
        (path / "Scripts/python.exe").touch()
        (path / "pyvenv.cfg").write_text("uv = 1\nversion = 3.10.8\n")
        dist = path / "Lib/site-packages/sample_pkg-1.0.dist-info"
        dist.mkdir(parents=True)
        (dist / "RECORD").write_text("sample.py,,\n../outside,,\n")
        (dist.parent / "sample.py").write_text("pass")
        return path

    def test_scan_and_config(self):
        (self.p / "uv.lock").touch()
        paths = []
        discovery.scan([str(self.root)], paths.append)
        data = workspace.collect(paths + paths)
        self.assertEqual(len(data["envs"]), 2)
        self.assertEqual(len([f for f in data["configs"] if Path(f["path"]).is_relative_to(self.root)]), 3)
        self.assertEqual(self.e["tool"], "uv")

    def test_constraints(self):
        (self.p / "requirements.txt").write_text("sample-pkg>=2\n")
        with self.assertRaises(ValueError):
            compatibility.check(self.p, self.e)
        (self.p / "requirements.txt").write_text("sample_pkg<2\n")
        compatibility.check(self.p, self.e)
        (self.p / "pyproject.toml").write_text('[project]\nrequires-python=">=3.12"')
        with self.assertRaises(ValueError):
            compatibility.check(self.p, self.e)

    def test_links(self):
        self.ws.revision = 0
        self.ws.options["shared"] = inventory.describe(self.b)["id"]
        shared_env.use_shared(self.ws, self.p, self.e, "")
        r = records.record(discovery.load("records.json", [])[0]["key"])
        self.assertEqual(r["id"], self.e["id"])
        self.assertEqual(r["packages"][0]["version"], "1.0")
        self.assertEqual(cleanup.validate(self.ws, self.e), self.a)
        with self.assertRaises(ValueError):
            cleanup.retire(self.ws, self.e, {})
        (self.a / "my_code.py").touch()
        with self.assertRaises(ValueError):
            cleanup.validate(self.ws, self.e)

    def test_duplicate_sizes(self):
        envs = self.ws.data["envs"]
        self.assertEqual(len(storage.duplicates(envs)), 1)
        rows = storage.measure(envs, "sample-pkg", "1.0")
        self.assertEqual([r["size"] for r in rows], [4, 4])
        self.assertEqual(rows[0]["skipped"], 1)

    def test_no_flags(self):
        for name in ["-r", "x & whoami", "../folder"]:
            with self.assertRaises(ValueError):
                operations.build(self.e, dict(action="install", name=name, source="pip"))
        with self.assertRaises(ValueError):
            shared_env.requirements(["sample"], "sample==1 --other")
        self.assertEqual(shared_env.requirements(["a","b"], "-b\na==1"), "a==1\n")

    def test_content_is_verified_not_inferred(self):
        envs = self.ws.data["envs"]
        result = storage.audit(envs, "sample-pkg", "1.0", True)
        self.assertEqual((result["verified"], result["shared"]), (4, 0))
        (self.b / "Lib/site-packages/sample.py").write_bytes(b"else")
        self.assertEqual(storage.audit(envs, "sample-pkg", "1.0", True)["verified"], 0)
        with self.assertRaises(InterruptedError):
            storage.audit(envs, "sample-pkg", "1.0", True, lambda:True)

    def test_existing_hardlink_not_double_counted(self):
        file_a = self.a / "Lib/site-packages/linked"
        file_a.write_bytes(b"already shared")
        os.link(file_a, self.b / "Lib/site-packages/linked")
        for folder in (self.a, self.b):
            (folder / "Lib/site-packages/sample_pkg-1.0.dist-info/RECORD").write_text("linked,,\n")
        result = storage.audit(self.ws.data["envs"], "sample-pkg", "1.0", True)
        self.assertEqual(result["shared"], len(b"already shared"))
        self.assertEqual(result["verified"], 0)

    def test_backend_guard(self):
        for root, version in ((self.a,"cu118"),(self.b,"cpu")):
            (root / ("Lib/site-packages/torch-2.0+" + version + ".dist-info")).mkdir()
        self.ws.revision = 0
        self.ws.options["shared"] = inventory.describe(self.b)["id"]
        self.assertFalse(research.reuse_options(self.ws, self.e["id"]))
        with self.assertRaises(ValueError):
            shared_env.use_shared(self.ws, self.p, self.e, "")
        self.assertNotIn("profiles", self.ws.options)
        shared_env.use_shared(self.ws, self.p, self.e, "", True)
        self.assertTrue(cleanup.preview(self.ws)[0]["reason"])

    def test_compare_snapshots_and_reuse(self):
        ident = self.e["id"]
        self.assertEqual(research.reuse_options(self.ws, ident)[0]["match"], 1)
        snap = records.snapshot(self.e, self.p, "", "test")
        (self.a / "Lib/site-packages/torch-2.6.0+cu124.dist-info").mkdir()
        report = research.compare(self.ws, dict(key=snap["key"], target=ident))
        self.assertEqual(report["new"]["backend"], "cu124")
        self.assertEqual(report["old"]["torch"], "")
        self.assertEqual(report["changes"][0]["kind"], "added")
        self.assertFalse(research.reuse_options(self.ws, ident))

    def test_scoped_plan_and_native_flags(self):
        (self.a / "Lib/site-packages/torch-2.0+cu118.dist-info").mkdir()
        (self.b / "Lib/site-packages/unrelated-4.dist-info").mkdir()
        (self.p / "requirements.txt").write_text("new-lib>=1\n")
        (self.p / "constraints.txt").write_text("not-a-dependency<1\n")
        (self.p / ".python-version").write_text("3.10")
        base = dict(id="test", version="3.10.8", issue="", kind="system", exe=sys.executable)
        with patch.object(shared_env, "tool_path", return_value="uv.exe"):
            data = dict(backend="cu118", local=True, selected=[self.e["id"]])
            plan = shared_env.plan(self.ws, base, data)
            self.assertNotIn("unrelated", plan["specs"])
            self.assertNotIn("not-a-dependency", plan["specs"])
            self.assertIn("new-lib>=1", plan["specs"])
            self.assertEqual(plan["cmd"].count("--torch-backend cu118"), 2)
            self.assertIn("--link-mode hardlink", plan["cmd"])
            self.assertTrue(Path(plan["target"]).is_relative_to(discovery.CACHE))
            self.assertFalse(Path(plan["target"]).exists())
            with self.assertRaises(ValueError):
                shared_env.plan(self.ws, base, dict(data, backend="--other"))
        self.assertTrue(compatibility.deps(self.p, "3.12.0")[1])

    def test_ui(self):
        self.assertEqual(translate("共用超集合"), "Shared environment")

    def test_cli_project_context(self):
        sub = self.p / "src"
        sub.mkdir()
        before = set(sub.iterdir())
        state = project_context.project(sub, sys.executable, {})
        self.assertEqual(state["project"], str(self.p))
        self.assertEqual(state["status"], "review")
        self.assertEqual(state["python"], self.e["exe"])
        self.assertEqual(project_context.project(sub, self.e["exe"], {})["status"], "matched")
        self.make(self.p / "venv")
        self.assertFalse(project_context.project(sub, self.e["exe"], {})["python"])
        self.assertEqual(before, set(sub.iterdir()))

    def test_install_preserves_user_path(self):
        original = "%USERPROFILE%/bin;custom;."
        bin_path = self.root / "py-cuff/bin"
        new = install.edit_path(original, bin_path)
        self.assertEqual(new, install.edit_path(new, bin_path))
        self.assertEqual(install.edit_path(new, bin_path, True), original)
        self.assertEqual(original, install.edit_path(original, bin_path, True))

    def test_cli_resolve_existing_and_ambiguous(self):
        selected, toolkit = project_context.resolve(self.p)
        self.assertEqual(selected["exe"], self.e["exe"])
        self.assertEqual(toolkit, "")
        self.make(self.p / "venv")
        with self.assertRaises(ValueError):
            project_context.resolve(self.p)

    @unittest.skipUnless(os.name == "nt", "Windows launchers")
    def test_new_projects_share_one_offline_runtime(self):
        import subprocess
        import launcher
        from io import StringIO
        from contextlib import redirect_stdout
        a = self.root / "blank-a"
        b = self.root / "blank-b"
        a.mkdir()
        b.mkdir()
        with patch.object(workspace, "candidates", return_value=[]):
            out = StringIO()
            with redirect_stdout(out):
                launcher.main(["--project", str(a)])
            selected = Path(out.getvalue().strip())
            self.assertTrue(selected.is_file())
            other, _ = project_context.resolve(b)
            self.assertEqual(str(selected), other["exe"])
            self.assertEqual(len(discovery.load("options.json", {})["profiles"]), 2)
            self.assertFalse(any(a.iterdir()) or any(b.iterdir()))
            with self.assertRaises(SystemExit) as result:
                launcher.main(["--project", str(a), "run", "--", "-c", "import sys;sys.exit(7)"])
            self.assertEqual(result.exception.code, 7)

    def test_diagnostics_scope_and_resolution(self):
        a, b = self.a / "Scripts", self.b / "Scripts"
        (b / "pip.exe").touch()
        values = dict(PATH=os.pathsep.join(map(str, [a,b,a])), VIRTUAL_ENV=str(self.b),
                      CUDA_PATH=str(self.root), PYTHONPATH=str(self.root), PIP_INDEX_URL="private")
        r = diagnostics.report(values, ({"PYTHONPATH":"user"}, {"PYTHONPATH":"machine"}))
        self.assertEqual(r["commands"]["python"][0], str(a / "python.exe"))
        issues = {msg["name"] for msg in r["issues"]}
        self.assertTrue({"PATH #3","pip","VIRTUAL_ENV","CUDA_PATH","PYTHONPATH"} <= issues)
        self.assertNotIn("private", str(r))

    def test_restore_project_link(self):
        self.ws.revision = 0
        self.ws.lock = threading.RLock()
        self.ws.known = {str(self.a), str(self.b)}
        self.ws.refresh = lambda: None
        self.ws.snapshot = lambda: self.ws.options
        self.ws.options["shared"] = inventory.describe(self.b)["id"]
        app = App.__new__(App)
        app.ws = self.ws
        app.api("useShared", dict(id=self.e["id"], path=str(self.p)))
        latest = app.api("records", {})[0]
        options = app.api("restore", latest)
        self.assertEqual(options["profiles"][0]["id"], self.e["id"])
        self.assertEqual(app.api("language", {"lang":"en"}), "en")
        self.assertEqual(discovery.load("options.json", {})["lang"], "en")

    @unittest.skipUnless(os.name == "nt" and operations.tool_path("uv", {}), "Needs Windows uv")
    def test_real_uv_offline(self):
        # Generate a private test wheel. No index, network or user environments.
        for version in ("1.0","2.0"):
            wheel = self.root / f"sample_pkg-{version}-py3-none-any.whl"
            with ZipFile(wheel, "w") as z:
                meta = f"sample_pkg-{version}.dist-info/"
                z.writestr(meta+"METADATA", f"Metadata-Version: 2.1\nName: sample-pkg\nVersion: {version}\n")
                z.writestr(meta+"WHEEL", "Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\nTag: py3-none-any\n")
                z.writestr(meta+"RECORD", "")
        base = dict(id="test-python", issue="", kind="system", version=".".join(map(str, sys.version_info[:3])), exe=sys.executable)
        self.ws.known = set()
        self.ws.revision = 0
        self.ws.lock = threading.RLock()
        self.ws.refresh = lambda: setattr(self.ws, "data", workspace.collect(self.ws.known))
        flags = dict(UV_OFFLINE="1", UV_NO_INDEX="1", UV_FIND_LINKS=self.root.as_uri(),
                     UV_CACHE_DIR=str(self.root / "cache"))
        with patch.object(shared_env, "HOME", self.root), patch.dict(os.environ, flags):
            for expected in ("2.0","1.0"):
                self.ws.data = workspace.collect([self.a])
                if expected == "1.0":
                    (self.p / "requirements.txt").write_text("sample-pkg<2\n")
                plan = shared_env.plan(self.ws, base, {"local": expected == "1.0"})
                shared_env.build_shared(self.ws, base, {}, plan, lambda line: None)
                dist = inventory.packages(self.ws.environment(self.ws.options["shared"]))
                self.assertIn(expected, [p["version"] for p in dist])


if __name__ == "__main__":
    unittest.main()
