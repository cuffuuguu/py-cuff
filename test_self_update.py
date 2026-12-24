"""Offline self-update tests. No remote, user preferences or installed apps are changed."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import discovery
from py_cuff import App
import self_update as app
import updates


def release(ver="0.3.0"):
    installer = b"test payload"
    sums = (hashlib.sha256(installer).hexdigest() + "  " + app.SETUP + "\n").encode()
    assets = [dict(name=name, digest="sha256:"+hashlib.sha256(b).hexdigest(), size=len(b),
                   browser_download_url=f"{app.ORIGIN}/releases/download/v{ver}/{name}",
                   state="uploaded") for name,b in [(app.SETUP,installer),(app.SUMS,sums)]]
    return dict(draft=False,prerelease=False,tag_name="v"+ver,
                html_url=app.ORIGIN+"/releases/tag/v"+ver,assets=assets), sums


class SelfUpdateTests(unittest.TestCase):
    def setUp(self):
        here = patch.object(app, "VERSION", "0.2.0")
        here.start()
        self.addCleanup(here.stop)
        pinned = patch.object(updates, "VERSION", "0.2.0")
        pinned.start()
        self.addCleanup(pinned.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        cache = patch.object(discovery, "CACHE", self.root/"state")
        cache.start()
        self.addCleanup(cache.stop)

    def test_stable_github_release_only(self):
        good, _ = release("0.12.1")
        self.assertEqual(app.parse_latest(good), "0.12.1")
        self.assertGreater(app.number("0.12.1"), app.number("0.2.10"))
        for values in (dict(prerelease=True), dict(draft=True), dict(tag_name="v0.3.0-rc1"),
                       dict(tag_name="../0.3.0"), dict(html_url="https://github.com/other/other")):
            with self.assertRaises(ValueError):
                app.parse_latest(dict(good, **values))
        for url in ["http://github.com/", "https://github.com.example.org/", "https://localhost/"]:
            with self.assertRaises(ValueError):
                app._trusted(url)

    def test_no_downgrade_or_stale_target(self):
        with patch.object(app, "latest", return_value=("0.1.0", {})), patch.object(app,"stage") as stage:
            self.assertEqual(app.apply()["state"],"current")
            stage.assert_not_called()
        with patch.object(app, "latest", return_value=("0.9.0", {})):
            with self.assertRaises(ValueError):
                app.apply(expected="0.8.0")

    def test_invalid_downloads_never_launch(self):
        data, sums = release()
        with patch.object(app,"_get",side_effect=[sums,"0"*64]), patch.object(subprocess,"run") as run:
            with self.assertRaisesRegex(ValueError,"checksum"):
                app.stage(data,self.root)
            run.assert_not_called()
            self.assertFalse(list(self.root.iterdir()))
        with patch.object(app,"_get",return_value=b"tampered"):
            with self.assertRaises(ValueError):
                app.download(data,self.root)

    def test_missing_ambiguous_or_unofficial_assets(self):
        for reason in ("missing","duplicate","host","oversize","no-digest"):
            data, _ = release()
            item = data["assets"][0]
            if reason=="missing": data["assets"].pop(0)
            if reason=="duplicate": data["assets"].append(item)
            if reason=="host": item["browser_download_url"]="https://example.org/setup.exe"
            if reason=="oversize": item["size"]=app.MAX_SIZE+1
            if reason=="no-digest": item["digest"]=None
            with self.assertRaises(ValueError):
                app.asset(data,app.SETUP)

    def test_first_run_upgrades_old_cache_schema(self):
        discovery.save(updates.CACHE, dict(time=int(updates.time.time()),sources={"torch":{}}))
        with patch.object(updates.threading,"Thread") as worker:
            updates.Checker().start()
            worker.assert_called_once()

    def test_release_notice_does_not_install(self):
        versions={k:v[2] for k,v in updates.SOURCES.items()}
        versions["app"] = "0.2.0"
        with patch.object(updates,"installed",return_value=versions), patch.object(
            updates,"fetch",side_effect=dict(versions,app="0.3.0").__getitem__), patch.object(app,"apply") as install:
            updates.check()
            self.assertIn("py-cuff",updates.report()["available"])
            install.assert_not_called()

    def test_gui_rejects_busy_environment(self):
        with patch.object(App, "__init__", return_value=None):
            client = App()
        import threading
        from types import SimpleNamespace
        client.ws=SimpleNamespace(lock=threading.RLock(), status={}, options={})
        client.lock=threading.Lock()
        client.checker=updates.Checker()
        client.jobs=[{"state":"running"}]
        client.updating=False
        client.audit={}
        client.port=8888
        with patch.object(app, "apply", return_value={"state":"current"}) as trigger, patch("py_cuff.VERSION","0.2.0"):
            with self.assertRaises(ValueError):
                client.api("self-update",dict(version="0.3.0"))
            trigger.assert_not_called()
            client.jobs=[]
            client.api("self-update",dict(version="0.3.0"))
            trigger.assert_called_once_with("0.3.0",8888)
            self.assertFalse(client.updating)

    def test_source_only_fast_forwards_a_clean_checkout(self):
        (self.root/".git").mkdir()
        with patch.object(app,"ROOT",self.root), patch.object(app,"_git",side_effect=[
                "main",app.ORIGIN+".git"," M user_work.py"]) as git:
            with self.assertRaises(ValueError):
                app.update_source("0.3.0")
            self.assertEqual(git.call_count,3)
        with patch.object(app,"ROOT",self.root), patch.object(app,"_git",side_effect=[
                "main",app.ORIGIN+".git","","","abc",'VERSION = "0.3.0"',"",""]) as git:
            app.update_source("0.3.0")
            git.assert_called_with("merge","--ff-only","--no-overwrite-ignore","abc")

    @unittest.skipUnless(os.name=="nt", "Windows installer")
    def test_existing_source_records_import_once(self):
        from windows.register import import_checkout_state
        checkout = self.root/"old"
        data = checkout/".pydeck"
        data.mkdir(parents=True)
        (checkout/"launcher.py").touch()
        (data/"options.json").write_text('{"lang":"zh"}')
        (data/"record-demo.json").write_text('{"packages":[]}')
        (data/"other.txt").write_text("unrelated")
        (self.root/"bin").mkdir()
        (self.root/"bin/install.json").write_text(json.dumps({"root":str(checkout)}))
        with patch.dict(os.environ,LOCALAPPDATA=str(self.root)):
            import_checkout_state(self.root)
            state=self.root/"py-cuff/state"
            self.assertEqual((state/"record-demo.json").read_bytes(),(data/"record-demo.json").read_bytes())
            self.assertFalse((state/"other.txt").exists())
            (state/"options.json").write_text('{"lang":"en"}')
            import_checkout_state(self.root)
            self.assertEqual((state/"options.json").read_text(),'{"lang":"en"}')
            self.assertEqual((data/"options.json").read_text(),'{"lang":"zh"}')


if __name__ == "__main__":
    unittest.main()
