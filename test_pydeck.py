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
import shared_env
import storage
import workspace
from pydeck import App
from language import translate


class Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        cache = patch.object(discovery, "CACHE", self.root / ".pydeck")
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

    def test_ui(self):
        self.assertEqual(translate("共用超集合"), "Shared environment")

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
        base = dict(issue="", kind="system", version=".".join(map(str, sys.version_info[:3])), exe=sys.executable)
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
                plan = shared_env.plan(self.ws, base, {})
                shared_env.build_shared(self.ws, base, {}, plan, lambda line: None)
                dist = inventory.packages(self.ws.environment(self.ws.options["shared"]))
                self.assertIn(expected, [p["version"] for p in dist])


if __name__ == "__main__":
    unittest.main()
