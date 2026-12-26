from layout import BIN, WINDOWS, VENV_PY, site_dir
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
import runtime_upgrade
import diagnostics
import install
import project_context
import purge
import shared_env
import storage
import updates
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
        self.ws.known = {str(self.a), str(self.b)}
        self.ws.options = {"tools": {}, "pins":[]}
        self.ws.data = workspace.collect([self.a, self.b])
        self.ws.environment = lambda ident: next(e for e in self.ws.data["envs"] if e["id"] == ident)
        self.e = next(e for e in self.ws.data["envs"] if Path(e["path"]) == self.a)

    def make(self, path):
        (path / BIN).mkdir(parents=True)
        (path / VENV_PY).touch(mode=0o755)
        (path / "pyvenv.cfg").write_text("uv = 1\nversion = 3.10.8\n")
        dist = site_dir(path) / "sample_pkg-1.0.dist-info"
        dist.mkdir(parents=True)
        (dist / "RECORD").write_text("sample.py,,\n../outside,,\n")
        (dist.parent / "sample.py").write_text("pass")
        return path

    def test_shared_venv(self):
        self.ws.options["shared"] = self.e["id"]
        self.ws.refresh = lambda: None
        root = self.root / "新專案"
        root.mkdir()
        (root / "requirements.txt").write_text("sample-pkg==1.0\n")

        def create(cmd, **kwargs):
            self.assertIn("--offline", cmd)
            self.assertEqual(cmd[cmd.index("--python") + 1], self.e["exe"])
            dest = Path(cmd[-1])
            (dest / BIN).mkdir()
            (dest / VENV_PY).touch(mode=0o755)
            (site_dir(dest)).mkdir(parents=True)
            (dest / "pyvenv.cfg").write_text("uv = 1\nversion_info = 3.10.8\n")

        with patch("operations.tool_path", return_value="uv.exe"), patch("subprocess.run", create):
            result = project_context.shared_venv(self.ws, root)
        child = root / ".venv"
        self.assertEqual(Path(result["python"]), child / VENV_PY)
        self.assertEqual(inventory.shared_source(child), self.a)
        self.assertEqual(inventory.packages(inventory.describe(child)), [])
        compatibility.check(root, inventory.describe(child))
        (site_dir(child) / "sample_pkg-2.0.dist-info").mkdir()
        with self.assertRaises(ValueError):
            compatibility.check(root, inventory.describe(child))
        with self.assertRaises(ValueError):
            project_context.shared_venv(self.ws, root)
        self.ws.data = workspace.collect([self.a, child])
        self.ws.options["shared"] = None
        with self.assertRaisesRegex(ValueError, "Protected"):
            purge._validate(self.ws, str(self.a))

    def test_shared_venv_conflicts(self):
        root = self.root / "new"
        root.mkdir()
        self.ws.options["shared"] = self.e["id"]
        with patch("subprocess.run") as run:
            for name, content in [(".python-version", "3.9"), ("requirements.txt", "sample-pkg>=2")]:
                (root / name).write_text(content)
                with self.assertRaises(ValueError):
                    project_context.shared_venv(self.ws, root)
                (root / name).unlink()
                self.assertFalse((root / ".venv").exists())
            self.ws.options["profiles"] = [{"path": str(root), "id": "another"}]
            with self.assertRaises(ValueError):
                project_context.shared_venv(self.ws, root)
            run.assert_not_called()

    def test_scan_and_config(self):
        (self.p / "uv.lock").touch()
        paths = []
        discovery.scan([str(self.root)], paths.append)
        data = workspace.collect(paths + paths)
        self.assertEqual(len(data["envs"]), 2)
        self.assertEqual(len([f for f in data["configs"] if Path(f["path"]).is_relative_to(self.root)]), 3)
        self.assertEqual(self.e["tool"], "uv")

    def test_purge_archives_exact_environment_without_replacement(self):
        self.ws.refresh = lambda: None
        self.ws.options["profiles"] = [dict(path=str(self.p), id=self.e["id"], toolkit="")]
        (self.p / "work.py").write_text("pass")
        purge.execute(self.ws, [str(self.a)], output=lambda _: None)
        self.assertTrue(self.a.exists())
        path = purge.execute(self.ws, [str(self.a)], apply=True, output=lambda _: None)
        report = discovery.load(path.name, {})
        self.assertEqual(report["removed"], [str(self.a)])
        self.assertEqual(report["snapshots"][0]["packages"][0]["version"], "1.0")
        self.assertEqual(report["snapshots"][0]["archive"]["links"][0]["path"], str(self.p))
        self.assertFalse(self.a.exists())
        self.assertTrue((self.p / "work.py").exists())
        self.assertTrue(self.b.exists())
        self.assertEqual(self.ws.options["profiles"], [])

    def test_purge_preflight_rejects_wrong_paths_and_protected_environments(self):
        with patch.object(purge, "_remove") as remove:
            for path in [str(self.p), ".", str(self.a / ".."), str(self.root / "*")]:
                with self.assertRaises(ValueError):
                    purge.execute(self.ws, [str(self.a),path], True, lambda _:None)
            self.ws.options["shared"] = self.e["id"]
            with self.assertRaises(ValueError):
                purge.execute(self.ws, [str(self.a)], True, lambda _:None)
            remove.assert_not_called()

    def test_purge_stops_whole_batch_if_snapshot_is_unreadable(self):
        other = self.make(self.root / "third/venv")
        self.ws.data = workspace.collect([self.a,other])
        with patch.object(purge, "_remove") as remove, patch.object(records, "record", return_value=None):
            with self.assertRaises(ValueError):
                purge.execute(self.ws, [str(self.a),str(other)], True, lambda _:None)
            remove.assert_not_called()

    def test_purge_conda_only_uses_named_prefix(self):
        import subprocess
        target = self.root / "conda/envs/test-env"
        for folder in ["conda-meta",site_dir(target).relative_to(target),BIN]:
            (target / folder).mkdir(parents=True,exist_ok=True)
        (target / "conda-meta/history").touch()
        (target / "conda-meta/python-3.10.2-build0.json").write_text("{}")
        (target / ("python.exe" if WINDOWS else "bin/python")).touch(mode=0o755)
        self.ws.data = workspace.collect([target])
        def simulate(cmd, **kwargs):
            self.assertEqual(cmd[1:5], ["env", "remove", "--prefix", str(target)])
            self.assertFalse(kwargs["shell"])
            target.rename(self.root / "removed")
        self.ws.refresh = lambda: None
        with patch.object(purge,"tool_path",return_value="conda.exe"), patch.object(subprocess,"run",side_effect=simulate):
            receipt = purge.execute(self.ws, [str(target)], True, lambda _:None)
        self.assertEqual(discovery.load(receipt.name, {})["snapshots"][0]["archive"]["condaBuilds"],["python-3.10.2-build0"])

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

    def test_one_user_site_visible_to_two_interpreters(self):
        envs = self.ws.data["envs"]
        item = dict(name="sample", version="1.0", source="user")
        with patch.object(storage, "packages", return_value=[item]):
            self.assertEqual(storage.duplicates(envs), [])
            self.assertEqual(len(storage.measure(envs, "sample", "1.0")), 1)

    def test_reuse_without_global_build_snapshots_before_recycle(self):
        from types import SimpleNamespace
        replacement = inventory.describe(self.b)
        with patch.object(workspace, "candidates", return_value=[]):
            target, _ = project_context.resolve(self.p, str(self.b))
            self.assertEqual(target["id"], replacement["id"])
            ws = workspace.Workspace()
            self.assertNotIn("shared", ws.options)
            before = records.record(discovery.load("records.json", [])[0]["key"])
            self.assertEqual(before["environment"], str(self.a))
            self.assertEqual(before["venv"]["version"], "3.10.8")
            self.assertEqual(before["runtime"]["python"], "3.10.8")
            row = next(r for r in cleanup.preview(ws) if r["id"] == self.e["id"])
            self.assertEqual(row["target"], str(self.b))
            args = dict(token=row["token"], tested=True, confirmation=str(self.a))

            def simulate_recycle(path):
                # Only move a test fixture, and require a readable snapshot first.
                saved = records.record(discovery.load("records.json", [])[0]["key"])
                self.assertEqual(saved["replacement"], str(self.b))
                self.assertEqual(saved["packages"][0]["version"], "1.0")
                self.assertEqual(Path(path), self.a)
                self.a.rename(self.root / "mock-bin")

            with patch.dict(sys.modules, {"send2trash":SimpleNamespace(send2trash=simulate_recycle)}):
                cleanup.retire(ws, self.e, args)
            self.assertFalse(self.a.exists())
            self.assertTrue(self.b.exists())
            self.assertEqual(project_context.resolve(self.p)[0]["id"], target["id"])

    def test_cleanup_rejects_changed_target_and_unreadable_snapshot(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        recycle = Mock()
        self.ws.options["profiles"] = [dict(path=str(self.p), id=inventory.environment_id(self.b), toolkit="")]
        args = dict(tested=True, confirmation=str(self.a), token=cleanup._plan(self.ws, self.e)["token"])
        with patch.dict(sys.modules, {"send2trash":SimpleNamespace(send2trash=recycle)}):
            with patch.object(cleanup, "record", return_value=None), self.assertRaises(ValueError):
                cleanup.retire(self.ws, self.e, args)
            (site_dir(self.b) / "extra-1.dist-info").mkdir()
            with self.assertRaises(ValueError):
                cleanup.retire(self.ws, self.e, args)
            (self.b / "pyvenv.cfg").write_text("version = 3.12.0\n")
            with self.assertRaises(ValueError):
                cleanup.validate(self.ws, self.e)
            recycle.assert_not_called()

    def test_run_project_before_and_after_retiring_venv(self):
        from types import SimpleNamespace
        import launcher
        import subprocess
        import venv
        project = self.root / "training"
        old, keep = project / ".venv", self.root / "vision"
        for folder in (old, keep):
            venv.EnvBuilder(with_pip=False, symlinks=not WINDOWS).create(folder)
            site = site_dir(folder)
            (site / "model-1.0.dist-info").mkdir()
            (site / "model.py").write_text("def infer(x): return 2 * x")
        (project / "requirements.txt").write_text("model==1.0")
        script = project / "train.py"
        script.write_text("import model; assert model.infer(3) == 6")
        subprocess.run([str(old / VENV_PY), str(script)], check=True)
        with patch.object(workspace, "candidates", return_value=[]):
            project_context.resolve(project, str(keep))
            app = App()
            row = next(r for r in app.api("retirePreview", {}) if r["id"] == inventory.environment_id(old))
            self.assertEqual(row["target"], str(keep))
            def simulate(path):
                self.assertEqual(Path(path), old)
                old.rename(self.root / "test-recycle")
            with patch.dict(sys.modules, {"send2trash": SimpleNamespace(send2trash=simulate)}):
                app.api("retire", dict(id=row["id"], token=row["token"], confirmation=str(old), tested=True))
            self.assertFalse(old.exists())
            with self.assertRaises(SystemExit) as status:
                launcher.main(["--project", str(project), "run", "train.py"])
            self.assertEqual(status.exception.code, 0)
            self.assertEqual(app.api("records", {})[0]["environment"], str(old))

    def test_reusing_a_profile_keeps_cuda_choice(self):
        selected = inventory.describe(self.b)
        discovery.save("index.json", [str(self.b)])
        discovery.save("options.json", dict(pins=[],tools={},profiles=[
            dict(id=selected["id"], path=str(self.p), toolkit="previous-toolkit")]))
        with patch.object(workspace, "candidates", return_value=[]):
            self.assertEqual(project_context.resolve(self.p, str(self.b))[1], "previous-toolkit")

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
        (site_dir(self.b) / "sample.py").write_bytes(b"else")
        self.assertEqual(storage.audit(envs, "sample-pkg", "1.0", True)["verified"], 0)
        with self.assertRaises(InterruptedError):
            storage.audit(envs, "sample-pkg", "1.0", True, lambda:True)

    def test_existing_hardlink_not_double_counted(self):
        file_a = site_dir(self.a) / "linked"
        file_a.write_bytes(b"already shared")
        os.link(file_a, site_dir(self.b) / "linked")
        for folder in (self.a, self.b):
            (site_dir(folder) / "sample_pkg-1.0.dist-info/RECORD").write_text("linked,,\n")
        result = storage.audit(self.ws.data["envs"], "sample-pkg", "1.0", True)
        self.assertEqual(result["shared"], len(b"already shared"))
        self.assertEqual(result["verified"], 0)

    def test_backend_guard(self):
        for root, version in ((self.a,"cu118"),(self.b,"cpu")):
            (site_dir(root) / ("torch-2.0+" + version + ".dist-info")).mkdir()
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
        (site_dir(self.a) / "torch-2.6.0+cu124.dist-info").mkdir()
        report = research.compare(self.ws, dict(key=snap["key"], target=ident))
        self.assertEqual(report["new"]["backend"], "cu124")
        self.assertEqual(report["old"]["torch"], "")
        self.assertEqual(report["changes"][0]["kind"], "added")
        self.assertFalse(research.reuse_options(self.ws, ident))

    def test_scoped_plan_and_native_flags(self):
        (site_dir(self.a) / "torch-2.0+cu118.dist-info").mkdir()
        (site_dir(self.b) / "unrelated-4.dist-info").mkdir()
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

    def test_only_matching_stable_gpu_wheels(self):
        index = " ".join([
            "torch-2.9.0+cu135-cp315-cp315-win_amd64.whl",
            "torch-2.16.1%2Bcu135-cp315-cp315-win_amd64.whl",
            "torch-2.17.0rc1+cu135-cp315-cp315-win_amd64.whl",
            "torch-2.17.0+cu135-cp315-cp315t-win_amd64.whl",
            "torch-2.17.0+cu132-cp315-cp315-win_amd64.whl",
            "torch-2.17.0+cu135-cp315-cp315-linux_x86_64.whl",
        ])
        index = index.replace("win_amd64", runtime_upgrade.WHEEL_PLATFORM)
        self.assertEqual(updates.parse("wheel", index), "2.16.1")
        self.assertEqual(updates.parse("python", "Latest Python 3 Release - <b>Python 3.15.3</b>"), "3.15.3")
        with self.assertRaises(ValueError):
            updates.parse("torch", '{"info":{"version":"2.17.0rc1"}}')
        with self.assertRaises(ValueError):
            updates.parse("cuda", '{"info":{"version":"13.6.0","yanked":true}}')

    def test_update_failure_keeps_last_good_version(self):
        installed = dict(torch="2.16.0", wheel="2.16.0", cuda="13.5.1", python="3.15.3")
        releases = dict(installed, torch="2.17.0")
        with patch.object(updates, "installed", return_value=installed), patch.object(
                updates, "fetch", side_effect=releases.__getitem__):
            updates.check()
            self.assertEqual(updates.report()["available"], ["PyTorch"])
            del releases["torch"]
            updates.check()
            report = updates.report()
            self.assertEqual(report["available"], [])
            self.assertEqual(report["rows"][0]["latest"], "2.17.0")
            self.assertEqual(report["rows"][0]["status"], "unavailable")
            self.assertEqual(report["rows"][1]["status"], "current")

    def test_auto_update_schedule_honors_user_setting_and_cache(self):
        checker = updates.Checker()
        with patch.object(updates.threading, "Thread") as thread, patch.object(updates.time, "time", return_value=200000):
            updates.set_auto(False)
            checker.start()
            thread.assert_not_called()
            updates.set_auto(True)
            discovery.save(updates.CACHE, {"time":199990, "sources":{"app":{}}})
            checker.start()
            thread.assert_not_called()
            discovery.save(updates.CACHE, {"time":200000-updates.INTERVAL})
            checker.start()
            checker.start()
            thread.assert_called_once()
            thread.return_value.start.assert_called_once()

    def test_auto_disabled_manual_refresh_still_available(self):
        checker = updates.Checker()
        updates.set_auto(False)
        with patch.object(updates, "check") as refresh, patch.object(updates.threading, "Thread") as thread:
            checker.start(manual=True)
            thread.call_args.kwargs["target"]()
            refresh.assert_called_once()
            self.assertFalse(checker.running)
            self.assertFalse(updates.auto_enabled())

    def test_gpu_preview_does_not_install(self):
        app = App.__new__(App)
        app.ws = self.ws
        data = dict(action="runtime-install", default=True)
        with patch.object(runtime_upgrade, "provision") as install:
            plan = app.launch(data, True)
            self.assertEqual(plan["cmd"], "py-cuff upgrade --apply --default")
            self.assertNotIn(plan["toolkit"], plan["executable"])
            self.assertIn("#sha256=", plan["wheel"])
            with self.assertRaises(ValueError):
                app.launch(dict(data, cmd="py-cuff upgrade --apply"), False)
            install.assert_not_called()

    def test_failure_preserves_existing_default(self):
        self.ws.options.update(shared=self.e["id"], profiles=[{"path":str(self.p), "id":self.e["id"]}])
        with patch.object(runtime_upgrade, "provision"), patch.object(
                runtime_upgrade, "verify", side_effect=ValueError("GPU unavailable")):
            with self.assertRaises(ValueError):
                runtime_upgrade.upgrade(self.ws, print, True)
        self.assertEqual(self.ws.options["shared"], self.e["id"])
        self.assertEqual(self.ws.options["profiles"][0]["id"], self.e["id"])
        self.assertNotIn("aiRuntime", self.ws.options)

    def test_cuda_backend_with_no_uv_flag_support(self):
        (site_dir(self.a) / "torch-2.16.0+cu135.dist-info").mkdir()
        base = dict(version="3.15.3", exe=sys.executable, kind="system", issue="")
        with patch.object(shared_env, "tool_path", return_value="uv.exe"):
            plan = shared_env.plan(self.ws, base, dict(backend="cu135"))
        self.assertNotIn("--torch-backend cu135", plan["cmd"])
        self.assertEqual(plan["backend"], "cu135")
        self.assertIn(runtime_upgrade.WHEEL, plan["specs"])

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

    @unittest.skipUnless(WINDOWS, "Windows-specific integration")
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

    @unittest.skipUnless(operations.tool_path("uv", {}), "Needs uv")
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
            with redirect_stdout(StringIO()):
                launcher.main(["--project", str(b)])
            other, _ = project_context.resolve(b)
            self.assertNotEqual(str(selected), other["exe"])
            self.assertEqual(selected, a / ".venv" / VENV_PY)
            self.assertEqual(inventory.shared_source(a / ".venv"), inventory.shared_source(b / ".venv"))
            self.assertIsNotNone(inventory.shared_source(a / ".venv"))
            with self.assertRaises(SystemExit) as result:
                launcher.main(["--project", str(a), "run", "-c", "import sys;sys.exit(7)"])
            self.assertEqual(result.exception.code, 7)

    def test_diagnostics_without_python_or_pip_on_path(self):
        report = diagnostics.report({"PATH": str(self.root)}, ({}, {}))
        self.assertEqual(report["commands"]["python"], [])
        self.assertEqual(report["commands"]["pip"], [])
        self.assertTrue(any(item["name"] == "python" for item in report["issues"]))

    def test_diagnostics_scope_and_resolution(self):
        a, b = self.a / BIN, self.b / BIN
        (b / ("pip.exe" if WINDOWS else "pip")).touch(mode=0o755)
        values = dict(PATH=os.pathsep.join(map(str, [a,b,a])), VIRTUAL_ENV=str(self.b),
                      CUDA_PATH=str(self.root), PYTHONPATH=str(self.root), PIP_INDEX_URL="private")
        r = diagnostics.report(values, ({"PYTHONPATH":"user"}, {"PYTHONPATH":"machine"}))
        self.assertEqual(r["commands"]["python"][0], str(a / ("python.exe" if WINDOWS else "python")))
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
        app.updating = False
        app.api("useShared", dict(id=self.e["id"], path=str(self.p)))
        latest = app.api("records", {})[0]
        options = app.api("restore", latest)
        self.assertEqual(options["profiles"][0]["id"], self.e["id"])
        self.assertEqual(app.api("language", {"lang":"en"}), "en")
        self.assertEqual(discovery.load("options.json", {})["lang"], "en")

    @unittest.skipUnless(operations.tool_path("uv", {}), "Needs uv")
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
                if expected == "2.0":
                    old = self.ws.options["shared"]
                    self.ws.options["profiles"] = [dict(path=str(self.p), id=old, toolkit="")]
                    discovery.save("options.json", self.ws.options)
                else:
                    self.assertNotEqual(self.ws.options["shared"], old)
                    self.assertEqual(self.ws.options["profiles"][0]["id"], old)


if __name__ == "__main__":
    unittest.main()
