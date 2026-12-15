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


if __name__ == "__main__":
    unittest.main()
