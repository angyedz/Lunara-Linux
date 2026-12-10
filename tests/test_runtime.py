import importlib.util
import json
import os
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
        self.store = rt.Store(self.root / "modules", self.root / "units")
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

    def test_restrictive_umask_does_not_hide_installed_code(self):
        store = rt.Store(self.root / "lunara" / "modules", self.root / "units")
        mask = os.umask(0o077)
        try:
            with patch.object(rt, "missing_packages", return_value=[]):
                obj = store.install(self.bundle(extra=("bin/sub/helper", "#!/bin/sh\n")))
        finally:
            os.umask(mask)
        installed = store.directory / obj["id"]
        for path in (store.directory.parent, store.directory, installed,
                     installed / "bin", installed / "bin/sub"):
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o755, path)
        self.assertEqual(stat.S_IMODE((installed / "module.json").stat().st_mode), 0o644)
        self.assertEqual(stat.S_IMODE((installed / "bin/sub/helper").stat().st_mode), 0o755)
        self.assertEqual(stat.S_IMODE((store.directory / ".lock").stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.root.stat().st_mode), 0o700)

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

    def test_graph_validation(self):
        a = self.manifest | {"id": "a", "requires": ["b"]}
        b = self.manifest | {"id": "b"}
        rt.validate_graph({"a": a, "b": b})
        for graph in ({"a": a}, {"a": a, "b": b | {"requires": ["a"]}},
                      {"a": a, "b": b | {"conflicts": ["a"]}}):
            with self.assertRaises(rt.Error):
                rt.validate_graph(graph)

    def test_dependency_dropin_and_removal_guard(self):
        inactive = {"ActiveState": "inactive", "UnitFileState": "disabled"}
        with patch.object(rt, "missing_packages", return_value=[]), \
                patch.object(rt, "ctl") as ctl, patch.object(rt, "unit_state", return_value=inactive):
            with self.assertRaisesRegex(rt.Error, "missing runtime dependency"):
                self.store.install(self.bundle(id="consumer", requires=["provider"]))
            self.store.install(self.bundle(id="provider"))
            consumer = self.store.install(self.bundle(id="consumer", requires=["provider"]))
            text = self.store.dropin(consumer).read_text()
            self.assertIn("BindsTo=lunara-module-isolated@provider.service", text)
            self.assertIn("After=lunara-module-isolated@provider.service", text)
            ctl.assert_called_with("daemon-reload")
            with self.assertRaisesRegex(rt.Error, "required by"):
                self.store.remove("provider")
            self.store.remove("consumer")
            self.assertFalse(self.store.dropin(consumer).exists())
            self.store.remove("provider")

    def test_atomic_upgrade_and_preserved_data(self):
        inactive = {"ActiveState": "inactive", "UnitFileState": "disabled"}
        with patch.object(rt, "missing_packages", return_value=[]), \
                patch.object(rt, "unit_state", return_value=inactive):
            self.store.install(self.bundle())
            marker = self.root / "data"
            marker.write_text("persistent")
            obj = self.store.upgrade(self.bundle(version="2.0.0"))
            self.assertEqual(self.store.get(obj["id"])["version"], "2.0.0")
            self.assertEqual(marker.read_text(), "persistent")
            with patch.object(rt, "exchange", side_effect=OSError("unsupported")):
                with self.assertRaises(OSError):
                    self.store.upgrade(self.bundle(version="3.0.0"))
            self.assertEqual(self.store.get(obj["id"])["version"], "2.0.0")
            with self.assertRaises(rt.Error):
                self.store.upgrade(self.bundle(version="3.0.0", mode="native"), trust_root=True)

    def test_failed_reload_does_not_register_module(self):
        with patch.object(rt, "missing_packages", return_value=[]):
            self.store.install(self.bundle(id="provider"))
            with patch.object(rt, "ctl", side_effect=OSError("reload failed")):
                with self.assertRaises(OSError):
                    self.store.install(self.bundle(id="consumer", requires=["provider"]))
            self.assertEqual([x["id"] for x in self.store.entries()], ["provider"])

    def test_hybrid_requires_network_consent(self):
        with patch.object(rt, "missing_packages", return_value=[]):
            path = self.bundle(mode="hybrid", permissions=["network"])
            with self.assertRaisesRegex(rt.Error, "allow-network"):
                self.store.install(path)
            self.store.install(path, allow_network=True)
            self.assertEqual(self.store.get("runtime-demo")["mode"], "hybrid")
        for mode, permissions in (("isolated", ["network"]), ("hybrid", []),
                                  ("hybrid", ["network", "root"])):
            with self.assertRaises(rt.Error):
                rt.validate(self.manifest | {"mode": mode, "permissions": permissions})

    def test_rollback_two_versions(self):
        inactive = {"ActiveState": "inactive", "UnitFileState": "disabled"}
        with patch.object(rt, "missing_packages", return_value=[]), \
                patch.object(rt, "unit_state", return_value=inactive):
            self.store.install(self.bundle())
            with self.assertRaises(rt.Error):
                self.store.rollback("runtime-demo")
            self.store.upgrade(self.bundle(version="2.0.0"))
            self.assertEqual(self.store.previous("runtime-demo")["version"], "1.0.0")
            self.store.upgrade(self.bundle(version="3.0.0"))
            self.assertEqual(self.store.previous("runtime-demo")["version"], "2.0.0")
            self.store.rollback("runtime-demo")
            self.assertEqual(self.store.get("runtime-demo")["version"], "2.0.0")
            self.assertEqual(self.store.previous("runtime-demo")["version"], "3.0.0")
            self.store.remove("runtime-demo")
            self.assertFalse(self.store.previous_path("runtime-demo").exists())


if __name__ == "__main__":
    unittest.main()
