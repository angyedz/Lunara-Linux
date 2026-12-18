"""Public lpkg review entry point; no external hosts or services."""
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZIP_BZIP2, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lpkg"))
import runtime


class ModuleReviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.manifest = json.loads((ROOT / "lpkg/examples/runtime-demo/module.json").read_text())

    def archive(self, changes=None, extra=(), worker=True):
        bundle = self.work / "module.lmod"
        with ZipFile(bundle, "w") as archive:
            archive.writestr("module.json", json.dumps(self.manifest | (changes or {})))
            if worker:
                archive.writestr("bin/worker", "#!/bin/sh\nexit 91\n")
            for name, data in extra:
                archive.writestr(name, data)
        return bundle

    def cli(self, path, *args, check=True):
        return subprocess.run([sys.executable, str(ROOT / "lpkg/lpkg.py"), "module", "review",
                               str(path), *args], text=True, capture_output=True, timeout=5, check=check)

    def test_isolated_review_reports_digest_requirements_and_no_trust(self):
        path = self.archive({"package_versions": {"python3": {"min": "3.10", "before": "4"}},
                             "requires": ["provider"], "conflicts": ["another-module"]})
        report = json.loads(self.cli(path, "--json").stdout)
        self.assertEqual(report["source"], "local-file")
        self.assertEqual(report["signature_status"], "not-verified")
        self.assertFalse(report["trust_granted"])
        self.assertEqual(report["sha256"], hashlib.sha256(path.read_bytes()).hexdigest())
        row = report["module"]
        self.assertEqual(row["declared_permissions"], [])
        self.assertEqual(row["packages"], [{"name": "python3", "bounds": {"min": "3.10", "before": "4"}}])
        self.assertEqual(row["requires"], ["provider"])
        self.assertEqual(row["conflicts"], ["another-module"])
        self.assertEqual(report["runtime_policy"]["execution_user"], "dynamic-user")
        self.assertEqual(report["runtime_policy"]["install_flags"], ["--trust-code"])
        self.assertEqual(list(self.work.iterdir()), [path])

    def test_native_and_hybrid_display_effective_risks_and_explicit_flags(self):
        for mode, permission, flag, user in (("native", [], "--trust-root", "root"),
                                              ("hybrid", ["network"], "--allow-network", "dynamic-user")):
            with self.subTest(mode=mode):
                path = self.archive({"mode": mode, "permissions": permission})
                info = json.loads(self.cli(path, "--json").stdout)
                self.assertEqual(info["module"]["declared_permissions"], permission)
                self.assertIn("host network", info["runtime_policy"]["network"])
                self.assertEqual(info["runtime_policy"]["execution_user"], user)
                self.assertEqual(info["runtime_policy"]["install_flags"], ["--trust-code", flag])
                self.assertIn("signature not verified", self.cli(path).stdout)

    def test_before_runtime_store_network_or_module_entry_point(self):
        path = self.archive()
        argv = ["lpkg module", "review", str(path)]
        with patch.object(sys, "argv", argv), patch.object(runtime, "Store", side_effect=AssertionError), patch.object(
            runtime, "launch", side_effect=AssertionError
        ), patch("builtins.print"):
            runtime.main()

    def test_malformed_bundle_or_terminal_control_fails_as_a_whole(self):
        link = ZipInfo("bin/link")
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        for kwargs, error in (
            ({"worker": False}, "missing entrypoint"),
            ({"extra": [(link, "worker")]}, "only regular files"),
            ({"extra": [("bin/worker/child", "duplicate prefix")]}, "parent directory"),
            ({"extra": [("../\x1b[31m", "malicious name")]}, "unsafe path"),
            ({"extra": [("config/settings.json", '{"schema":1,"title":"demo","command":"sh"}')]},
             "invalid Settings integration schema"),
            ({"changes": {"permissions": ["network"]}}, "hybrid requires exactly"),
        ):
            with self.subTest(error=error):
                result = self.cli(self.archive(**kwargs), "--json", check=False)
                self.assertEqual(result.returncode, 1)
                self.assertIn(error, result.stderr)
                self.assertNotIn("\x1b", result.stderr)
                self.assertEqual(result.stdout, "")

    def test_zip_methods_without_bounded_streaming_are_refused(self):
        path = self.work / "other.lmod"
        with ZipFile(path, "w", compression=ZIP_BZIP2) as archive:
            archive.writestr("module.json", json.dumps(self.manifest))
            archive.writestr("bin/worker", "#!/bin/sh\n")
        result = self.cli(path, check=False)
        self.assertEqual(result.returncode, 1)
        self.assertIn("supports stored or DEFLATE ZIP members only", result.stderr)

    def test_local_fifo_and_symlink_are_not_opened_as_bundles(self):
        real = self.archive()
        link, fifo = self.work / "alias.lmod", self.work / "pipe.lmod"
        link.symlink_to(real)
        os.mkfifo(fifo)
        for path in (link, fifo):
            result = self.cli(path, check=False)
            self.assertEqual(result.returncode, 1)
            self.assertIn("regular, non-symlink", result.stderr)

    def install_cli(self, path, digest, store, operation="install", *flags):
        argv = ["lpkg module", operation, str(path), "--trust-code", "--expect-sha256", digest, *flags]
        with patch.object(sys, "argv", argv), patch.object(runtime, "require_root"), patch.object(
            runtime, "Store", return_value=store
        ), patch.object(runtime, "ctl", side_effect=AssertionError("unexpected service operation")), patch(
            "builtins.print"
        ) as output:
            runtime.main()
            return output.call_args.args

    def test_digest_is_bound_to_the_private_file_passed_to_the_real_installer(self):
        path = self.archive({"packages": []})
        reviewed = json.loads(self.cli(path, "--json").stdout)
        original = path.read_bytes()
        store = runtime.Store(self.work / "modules", self.work / "unit-files")
        install = store.install

        def change_path_before_unpack(snapshot, *flags):
            self.archive({"name": "Replaced after digest", "packages": []})
            self.assertNotEqual(path.read_bytes(), original)
            return install(snapshot, *flags)

        with patch.object(store, "install", side_effect=change_path_before_unpack):
            result = self.install_cli(path, reviewed["sha256"].upper(), store)
        row = store.get(reviewed["module"]["id"])
        self.assertEqual(row["name"], reviewed["module"]["name"])
        self.assertEqual(result[-1], "install complete; disabled and stopped")
        self.assertFalse(store.unit_root.exists())

    def test_changed_valid_bundle_is_rejected_before_both_install_and_upgrade(self):
        path = self.archive({"packages": []})
        digest = json.loads(self.cli(path, "--json").stdout)["sha256"]
        self.archive({"name": "Changed after review", "packages": []})
        store = runtime.Store(self.work / "modules", self.work / "unit-files")
        for action in ("install", "upgrade"):
            with self.subTest(action=action), self.assertRaisesRegex(runtime.Error, "differs from"):
                self.install_cli(path, digest, store, action)
        self.assertFalse(store.directory.exists())
        self.assertFalse(store.unit_root.exists())

    def test_digest_does_not_grant_trust_or_follow_symlinks(self):
        path = self.archive({"mode": "native", "packages": []})
        digest = json.loads(self.cli(path, "--json").stdout)["sha256"]
        store = runtime.Store(self.work / "modules", self.work / "unit-files")
        untrusted = subprocess.run(
            [sys.executable, str(ROOT / "lpkg/lpkg.py"), "module", "install", str(path),
             "--expect-sha256", digest], text=True, capture_output=True, timeout=5)
        self.assertEqual(untrusted.returncode, 2)
        self.assertIn("--trust-code", untrusted.stderr)
        link = self.work / "alias.lmod"
        link.symlink_to(path)
        with self.assertRaisesRegex(runtime.Error, "non-symlink"):
            self.install_cli(link, digest, store)
        with self.assertRaisesRegex(runtime.Error, "exactly 64 hexadecimal"):
            self.install_cli(path, "invalid", store)
        with self.assertRaisesRegex(runtime.Error, "explicit --trust-root required"):
            self.install_cli(path, digest, store)
        self.assertEqual(store.entries(), [])


if __name__ == "__main__":
    unittest.main()
