import importlib.util
import json
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("runtime", ROOT / "lpkg/runtime.py")
rt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rt)


class RuntimeTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = rt.Store(self.root / "modules")
        self.manifest = json.loads((ROOT / "lpkg/examples/runtime-demo/module.json").read_text())

    def bundle(self, extra=None, **changes):
        path = self.root / "demo.lmod"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("module.json", json.dumps(self.manifest | changes))
            archive.writestr("bin/worker", "#!/bin/sh\nexit 0\n")
            if extra:
                archive.writestr(*extra)
        return path

    def test_install_and_remove(self):
        with patch.object(rt, "missing_packages", return_value=[]):
            obj = self.store.install(self.bundle())
            self.assertEqual(self.store.get(obj["id"]), obj)
            self.assertTrue((self.store.directory / obj["id"] / "bin/worker").stat().st_mode & 0o111)
            with self.assertRaises(rt.Error):
                self.store.install(self.bundle())
        with patch.object(rt, "unit_state", return_value={"ActiveState": "active", "UnitFileState": "enabled"}):
            with self.assertRaises(rt.Error):
                self.store.remove(obj["id"])
        with patch.object(rt, "unit_state", return_value={"ActiveState": "inactive", "UnitFileState": "disabled"}):
            self.store.remove(obj["id"])
        self.assertEqual(self.store.entries(), [])

    def test_native_requires_explicit_trust(self):
        with patch.object(rt, "missing_packages", return_value=[]):
            path = self.bundle(mode="native")
            with self.assertRaises(rt.Error):
                self.store.install(path)
            self.assertEqual(self.store.entries(), [])
            self.store.install(path, trust_root=True)

    def test_missing_debs_does_not_install(self):
        with patch.object(rt, "missing_packages", return_value=["python3"]):
            with self.assertRaises(rt.Error):
                self.store.install(self.bundle())
        self.assertEqual(self.store.entries(), [])

    def test_traversal_and_symlinks(self):
        link = zipfile.ZipInfo("bin/link")
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        for extra in (("../escape", "bad"), ("/etc/escape", "bad"), (link, "/etc/passwd")):
            with self.subTest(extra=extra), self.assertRaises(rt.Error):
                self.store.install(self.bundle(extra=extra))
        self.assertFalse((self.root / "escape").exists())
        self.assertEqual(self.store.entries(), [])

    def test_manifest_validation(self):
        for changes in ({"id": "../escape"}, {"entrypoint": "bin/../x"},
                        {"packages": ["--option"]}, {"mode": "hybrid"},
                        {"script": "bad"}):
            with self.assertRaises(rt.Error):
                rt.validate(self.manifest | changes)

    def test_safe_mode_blocks_runner(self):
        with patch.object(rt, "safe_mode", return_value=True), patch.object(rt, "missing_packages", return_value=[]):
            self.store.install(self.bundle())
            with self.assertRaisesRegex(rt.Error, "safe mode"):
                rt.launch(self.store, "runtime-demo", "isolated")


if __name__ == "__main__":
    unittest.main()
