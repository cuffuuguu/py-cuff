"""Sandbox integration tests run uv offline against disposable local wheels."""
from layout import BIN, WINDOWS, VENV_PY, site_dir
import json
import os
from pathlib import Path
import subprocess
import tempfile
from unittest.mock import patch

import discovery
import inventory
import launcher
import project_sync
import sandbox
from py_cuff import App
from test_project_sync import UvFixture


class SandboxTests(UvFixture):
    def cli(self, *args, code=0):
        with self.assertRaises(SystemExit) as done:
            launcher.dispatch(["--project", str(self.project), *args])
        self.assertEqual(done.exception.code, code)

    def test_disposable_override_and_args(self):
        project_sync.prepare(self.project)
        before = {p:p.read_bytes() for p in discovery.CACHE.glob("*.json")}
        script = self.project / "script with space.py"
        script.write_text("""
import common, privatepkg, sys, os, json
from pathlib import Path
Path("result.json").write_text(json.dumps([sys.prefix, common.version, sys.argv[1:]]))
assert Path(os.environ["UV_PROJECT_ENVIRONMENT"]) == Path(sys.prefix)
assert Path(os.environ["VIRTUAL_ENV"]) == Path(sys.prefix)
assert Path(os.environ["UV_PYTHON"]) == Path(sys.executable)
assert Path(os.environ["PIP_PYTHON"]) == Path(sys.executable)
assert "PIP_TARGET" not in os.environ and "UV_TARGET" not in os.environ
assert Path(privatepkg.__file__).is_relative_to(Path(sys.prefix))
""")
        variables = dict(UV_TARGET=str(self.shared), PIP_TARGET=str(self.shared),
                         PIP_PYTHON=str(self.shared/VENV_PY),
                         UV_PROJECT_ENVIRONMENT=str(self.local), VIRTUAL_ENV=str(self.local))
        with patch.dict(os.environ, variables):
            self.cli("sandbox", "run", "--with", "privatepkg", "--with=common==2.0",
                     script.name, "中文 空格", "--with", "-m")
        folder, version, args = json.loads((self.project/"result.json").read_text())
        self.assertFalse(Path(folder).exists())
        self.assertEqual(version, "2.0")
        self.assertEqual(args, ["中文 空格", "--with", "-m"])
        self.assertEqual((site_dir(self.shared) / "common.py").read_text(), "version = '1.0'\n")
        self.assertFalse((self.site/"privatepkg.py").exists())
        self.assertFalse((site_dir(self.shared) / "privatepkg.py").exists())
        self.assertEqual(before, {p:p.read_bytes() for p in discovery.CACHE.glob("*.json")})

    def test_shared_import_error_and_cleanup(self):
        self.cli("sandbox", "run", "-c",
                 "import common,sys,pathlib; pathlib.Path('where').write_text(sys.prefix); "
                 "assert common.version=='1.0'; sys.exit(17)", code=17)
        self.assertFalse(Path((self.project/"where").read_text()).exists())
        self.assertFalse(self.local.exists())
        self.assertFalse((self.project/"uv.lock").exists())

    def test_no_default_and_failure_cleanup(self):
        discovery.save("options.json", {"tools":{"uv":self.uv}})
        with patch("sandbox.TemporaryDirectory", side_effect=lambda **kw:
                   tempfile.TemporaryDirectory(dir=self.root, **kw)):
            self.cli("sandbox", "run", "--with", "privatepkg", "-c", "import privatepkg")
            with self.assertRaises(subprocess.CalledProcessError):
                sandbox.experiment(self.project, ["-c", "assert False"], ["missing-wheel-xyz"])
            with patch("sandbox.subprocess.call", side_effect=KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):
                    sandbox.experiment(self.project, ["-c", "pass"])
        self.assertFalse(list(self.root.glob("py-cuff-sandbox-*")))
        self.assertNotIn("shared", discovery.load("options.json", {}))
        self.assertFalse(any(self.project.iterdir()))

    def test_run_first_uses_local_and_rejects_redirect(self):
        self.cli("run", "-c", "import sys,pathlib;pathlib.Path('used').write_text(sys.prefix,encoding='utf-8')")
        self.assertEqual(Path((self.project/"used").read_text(encoding="utf-8")), self.local)
        self.assertEqual(inventory.shared_source(self.local), self.shared)
        with self.assertRaises(ValueError):
            sandbox.run_project(self.project, ["-m", "pip", "install", "--target", str(self.shared), "privatepkg"])

    def test_direct_link_protection(self):
        opts = discovery.load("options.json", {})
        opts["profiles"] = [dict(id=opts["shared"], path=str(self.project), toolkit="")]
        discovery.save("options.json", opts)
        for args in (["-m","pip","install","privatepkg"], ["-m","uv","pip","uninstall","common"],
                     ["-I","-m","ensurepip"]):
            with self.assertRaisesRegex(ValueError, "受保護"):
                sandbox.run_project(self.project, args)
        self.cli("run","-c","import common,sys,pathlib;pathlib.Path('where').write_text(sys.prefix)")
        temp = Path((self.project/"where").read_text())
        self.assertNotEqual(temp, self.shared)
        self.assertFalse(temp.exists())
        self.assertFalse(self.local.exists())

    def test_gui_and_tui_protect_sources_even_after_default_changes(self):
        project_sync.prepare(self.project)
        app = App()
        ident = inventory.environment_id(self.shared)
        for default in (ident, None):
            app.ws.options["shared"] = default
            for action in ("install", "remove", "upgrade", "bootstrap", "sync", "add", "drop"):
                for preview in (True, False):
                    with self.assertRaisesRegex(ValueError, "受保護"):
                        app.launch(dict(id=ident, action=action), preview)
            self.assertIn("cmd", app.launch(dict(id=ident, action="check"), True))

    def test_invalid_specs_or_missing_source_fail_closed(self):
        for value in ("--target", "name @ https://example.invalid/pkg.whl", "not a package"):
            with self.assertRaises(ValueError):
                sandbox.experiment(self.project, ["-c", "pass"], [value])
        discovery.save("index.json", [])
        with self.assertRaises(ValueError):
            sandbox.experiment(self.project, ["-c", "pass"])

    def test_nested_uv_targets_scratch_and_never_syncs_project(self):
        project_sync.prepare(self.project)
        manifest = self.project / "pyproject.toml"
        contents = '[project]\nname="keep"\nversion="1.0"\ndependencies=["missing-wheel"]\n'
        manifest.write_text(contents)
        script = self.project / "test.py"
        script.write_text("""
import sys, subprocess
from pathlib import Path
subprocess.run(["uv", "pip", "install", "--offline", "privatepkg"], check=True)
import privatepkg
assert Path(privatepkg.__file__).is_relative_to(Path(sys.prefix))
subprocess.run(["uv", "pip", "uninstall", "common"], check=True)
""")
        self.cli("sandbox", "run", "test.py")
        self.assertFalse((self.project/"uv.lock").exists())
        self.assertEqual(manifest.read_text(), contents)
        self.assertTrue((site_dir(self.shared) / "common.py").exists())
        self.assertFalse((site_dir(self.shared) / "privatepkg.py").exists())
        self.assertFalse((self.site/"privatepkg.py").exists())
        self.assertTrue((self.site/"common-1.0.dist-info/py-cuff.shared").exists())

    def test_gpu_provision_does_not_write_protected_runtime(self):
        import runtime_upgrade
        app = App()
        with patch.object(runtime_upgrade, "ENV", self.shared), \
                patch.object(runtime_upgrade, "provision") as install, \
                patch.object(runtime_upgrade, "verify", side_effect=ValueError("verification failed")):
            with self.assertRaisesRegex(ValueError, "verification failed"):
                runtime_upgrade.upgrade(app.ws, lambda msg: None)
            install.assert_not_called()
