"""Local wheels only. No system package changes or external index."""
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import discovery
import inventory
import operations
import project_sync


def wheel(folder, name, version, needs=""):
    meta = f"{name}-{version}.dist-info/"
    data = {name+".py": f"version = '{version}'\n",
            meta+"METADATA": f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n{needs}",
            meta+"WHEEL": "Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\nTag: py3-none-any\n"}
    data[meta+"RECORD"] = "".join(p+",,\n" for p in [*data, meta+"RECORD"])
    with ZipFile(folder/f"{name}-{version}-py3-none-any.whl", "w") as z:
        for p, content in data.items():
            z.writestr(p, content)


@unittest.skipUnless(os.name == "nt" and operations.tool_path("uv", {}), "Needs Windows uv")
class UvFixture(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.project = self.root / "新 project"
        self.project.mkdir()
        self.uv = operations.tool_path("uv", {})
        self.shared = self.root / "shared"
        self.local = self.project / ".venv"
        self.site = self.local / "Lib/site-packages"
        flags = dict(UV_OFFLINE="1", UV_NO_INDEX="1", UV_FIND_LINKS=self.root.as_uri(),
                     UV_CACHE_DIR=str(self.root / "cache"))
        for p in (patch.dict(os.environ, flags), patch.object(discovery, "CACHE", self.root/"state"),
                  patch("workspace.candidates", return_value=[])):
            p.start()
            self.addCleanup(p.stop)
        wheel(self.root, "common", "1.0")
        wheel(self.root, "common", "2.0")
        wheel(self.root, "privatepkg", "1.0", "Requires-Dist: common>=1\n")
        self.command("venv", "--python", sys.executable, self.shared)
        self.command("pip", "install", "--python", self.shared/"Scripts/python.exe", "common==1.0")
        discovery.save("index.json", [str(self.shared)])
        discovery.save("options.json", dict(shared=inventory.environment_id(self.shared),
                       tools=dict(uv=self.uv), profiles=[], pins=[]))

    def command(self, *args):
        subprocess.run([self.uv, *args], cwd=self.project, check=True)


class ProjectSyncTests(UvFixture):
    def test_reuse_missing_conflict_and_repeat(self):
        req = self.project / "requirements.txt"
        req.write_text("common>=1\nprivatepkg\n")
        for _ in range(2):
            result = project_sync.prepare(self.project)
            self.assertEqual([r["name"] for r in result["local"]], ["privatepkg"])
            self.assertFalse((self.site/"common.py").exists())
        req.write_text("common==2.0\nprivatepkg\n")
        result = project_sync.prepare(self.project)
        self.assertTrue((self.site/"common.py").exists())
        subprocess.run([result["python"], "-I", "-c", "import common; assert common.version=='2.0'"], check=True)
        self.assertEqual((self.shared/"Lib/site-packages/common.py").read_text(), "version = '1.0'\n")
        self.assertFalse((self.shared/"Lib/site-packages/privatepkg.py").exists())

    def test_native_uv_sync_and_lock(self):
        project = self.project/"pyproject.toml"
        project.write_text('[project]\nname="demo"\nversion="1.0"\nrequires-python=">=3.9"\n'
                           'dependencies=["common==1.0","privatepkg"]\n')
        result = project_sync.prepare(self.project)
        self.command("sync")
        lock = (self.project/"uv.lock").read_bytes()
        project_sync.prepare(self.project)
        self.command("sync", "--locked")
        self.assertEqual((self.project/"uv.lock").read_bytes(), lock)
        self.assertTrue((self.site/"privatepkg.py").is_file())
        self.assertFalse((self.site/"common.py").exists())
        self.assertTrue((self.site/"common-1.0.dist-info/py-cuff.shared").is_file())
        subprocess.run([result["python"], "-I", "-c", "import common; assert common.version=='1.0'"], check=True)
        project.write_text(project.read_text().replace("common==1.0", "common==2.0"))
        self.command("lock")
        project_sync.prepare(self.project)
        self.assertTrue((self.site/"common.py").exists())
        self.assertEqual((self.shared/"Lib/site-packages/common.py").read_text(), "version = '1.0'\n")

    def test_preserve_unmanaged_venv(self):
        self.command("venv", "--python", sys.executable, self.local)
        (self.project/"requirements.txt").write_text("privatepkg")
        self.assertEqual(project_sync.prepare(self.project)["mode"], "existing")
        self.assertFalse((self.site/"privatepkg.py").exists())
        self.assertIsNone(inventory.shared_source(self.local))

    def test_refresh_and_registration_boundaries(self):
        project_sync.prepare(self.project)
        record = self.site / "common-1.0.dist-info/RECORD"
        original = record.read_text()
        self.assertTrue(all(line.startswith("common-1.0.dist-info/") for line in original.splitlines()))
        record.write_text(original + "../outside.py,,\n")
        with self.assertRaises(ValueError):
            project_sync.prepare(self.project)
        record.write_text(original)
        self.command("pip", "install", "--python", self.shared/"Scripts/python.exe", "common==2.0")
        result = project_sync.prepare(self.project)
        self.assertFalse(record.exists())
        self.assertTrue((self.site/"common-2.0.dist-info/py-cuff.shared").exists())
        self.assertFalse(result["local"])
        subprocess.run([result["python"], "-I", "-c", "import common; assert common.version=='2.0'"], check=True)
