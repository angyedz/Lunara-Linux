"""Small, controlled LMR upgrade faults: no host package/service changes."""
from contextlib import redirect_stdout
import errno
from io import StringIO
import json
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from urllib.error import URLError
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lpkg"))
import ota
import runtime as rt

MODULE = "runtime-demo"
QUIET = {"ActiveState": "inactive", "UnitFileState": "disabled"}

# Exercise the real lpkg command and runtime code in a child, replacing only
# host-dependent plumbing and the process handoff (so the fixture can inject
# the timing barrier). The store is entirely below the disposable directory.
INTERRUPT_CHILD = r"""
import os
from pathlib import Path
import runpy
import sys
import time

repo, work, bundle = map(Path, sys.argv[1:])
sys.path.insert(0, str(repo / "lpkg"))
import runtime

store = runtime.Store(work / "modules", work / "units")
runtime.Store = lambda: store
runtime.require_root = lambda: None
runtime.missing_packages = lambda _: []
runtime.unit_state = lambda _: {"ActiveState": "inactive", "UnitFileState": "disabled"}

def before_exchange(staged, current):
    assert staged.parent == current.parent == store.directory
    assert staged.name.startswith(".upgrade-") and current.name == "runtime-demo"
    assert runtime.read_manifest(staged / "module.json")["version"] == "3.0.0"
    (work / "before-first-exchange").touch()
    while True:
        time.sleep(1)

runtime.exchange = before_exchange

def dispatch(executable, arguments):
    assert executable == "/usr/bin/python3"
    assert Path(arguments[1]) == repo / "lpkg/runtime.py"
    sys.argv = arguments[1:]
    runtime.main()
    raise SystemExit(0)

os.execv = dispatch
sys.argv = [str(repo / "lpkg/lpkg.py"), "module", "upgrade", str(bundle), "--trust-code"]
runpy.run_path(str(repo / "lpkg/lpkg.py"), run_name="__main__")
"""


class UpgradeFaultTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.store = rt.Store(self.work / "modules", self.work / "units")
        self.addCleanup(self.start_patch(rt, "require_root").stop)
        self.addCleanup(self.start_patch(rt, "missing_packages", return_value=[]).stop)
        self.addCleanup(self.start_patch(rt, "unit_state", return_value=QUIET).stop)
        self.cli("install", str(self.bundle("1.0.0")), "--trust-code")
        self.cli("upgrade", str(self.bundle("2.0.0")), "--trust-code")
        self.update = self.bundle("3.0.0")
        state_dir = self.work / "state" / MODULE
        state_dir.mkdir(parents=True)
        self.data = state_dir / "application-state"
        self.data.write_bytes(b"persisted after 2.0.0\n")
        self.data_inode = self.data.stat().st_ino

    @staticmethod
    def start_patch(target, name, **kwargs):
        p = patch.object(target, name, **kwargs)
        p.start()
        return p

    def bundle(self, version):
        manifest = json.loads((ROOT / "lpkg/examples/runtime-demo/module.json").read_text())
        path = self.work / f"{version}.lmod"
        with ZipFile(path, "w") as archive:
            archive.writestr("module.json", json.dumps(manifest | {"version": version}))
            archive.writestr("bin/worker", f"#!/bin/sh\n# fixture version {version}\nexit 0\n")
        return path

    def cli(self, *args):
        output = StringIO()
        with patch.object(rt, "Store", return_value=self.store), \
                patch.object(sys, "argv", ["lpkg module", *args]), redirect_stdout(output):
            rt.main()
        return output.getvalue()

    def assert_old_generations_and_state(self):
        self.assertEqual(self.cli("history", MODULE).splitlines(),
                         ["current 2.0.0", "previous 1.0.0"])
        self.assertIn(b"version 2.0.0", (self.store.directory / MODULE / "bin/worker").read_bytes())
        self.assertIn(b"version 1.0.0",
                      (self.store.previous_path(MODULE) / "bin/worker").read_bytes())
        self.assertEqual(self.data.read_bytes(), b"persisted after 2.0.0\n")
        self.assertEqual(self.data.stat().st_ino, self.data_inode)

    def test_sigkill_after_staging_before_exchange_keeps_installed_version(self):
        child = subprocess.Popen(
            [sys.executable, "-c", INTERRUPT_CHILD, str(ROOT), str(self.work), str(self.update)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        marker = self.work / "before-first-exchange"
        try:
            deadline = time.monotonic() + 5
            while not marker.exists() and child.poll() is None and time.monotonic() < deadline:
                time.sleep(0.02)
        finally:
            if child.poll() is None:
                child.kill()
            stdout, stderr = child.communicate(timeout=5)
        self.assertTrue(marker.exists(), f"upgrade did not reach the staging barrier: {stderr}")
        self.assertEqual(child.returncode, -signal.SIGKILL, (stdout, stderr))
        self.assert_old_generations_and_state()
        debris = list(self.store.directory.glob(".upgrade-*"))
        self.assertEqual(len(debris), 1)
        self.assertEqual(rt.read_manifest(debris[0] / "module.json")["version"], "3.0.0")
        # No stale lock: the next normal upgrade acquires it and can proceed.
        self.assertIn("3.0.0 upgrade complete", self.cli("upgrade", str(self.update), "--trust-code"))
        self.assertEqual(self.data.read_bytes(), b"persisted after 2.0.0\n")
        self.assertEqual(self.data.stat().st_ino, self.data_inode)

    def test_enospc_halfway_through_unpack_keeps_installed_version(self):
        original = Path.open

        def open_path(path, mode="r", *args, **kwargs):
            if mode == "xb" and path.name == "worker" and path.parent.parent.name.startswith(".upgrade-"):
                self.assertTrue((path.parent.parent / "module.json").is_file())
                raise OSError(errno.ENOSPC, "simulated full staging filesystem")
            return original(path, mode, *args, **kwargs)

        with patch.object(Path, "open", open_path):
            with self.assertRaises(OSError) as exc:
                self.cli("upgrade", str(self.update), "--trust-code")
        self.assertEqual(exc.exception.errno, errno.ENOSPC)
        self.assert_old_generations_and_state()
        self.assertEqual(list(self.store.directory.glob(".upgrade-*")), [])

    def test_enospc_retaining_previous_version_rolls_back_first_exchange(self):
        original = rt.exchange
        calls = []

        def exchange(left, right):
            calls.append((left, right))
            if len(calls) == 2:
                self.assertEqual(right, self.store.previous_path(MODULE))
                self.assertEqual(self.store.get(MODULE)["version"], "3.0.0")
                raise OSError(errno.ENOSPC, "simulated failure retaining previous version")
            return original(left, right)

        with patch.object(rt, "exchange", side_effect=exchange):
            with self.assertRaises(OSError) as exc:
                self.cli("upgrade", str(self.update), "--trust-code")
        self.assertEqual(exc.exception.errno, errno.ENOSPC)
        self.assertEqual(len(calls), 3)
        self.assertEqual(calls[0], calls[2])
        self.assert_old_generations_and_state()
        self.assertEqual(list(self.store.directory.glob(".upgrade-*")), [])

    def test_signed_ota_transfer_failure_never_commits_partial_bundle(self):
        config = self.work / "mock-ota-config"
        config.mkdir()
        catalog_entry = {"version": "3.0.0", "size": self.update.stat().st_size,
                         "sha256": "a" * 64}
        # Signing/transport integration is covered elsewhere. At the point
        # after an accepted catalog, inject a lost connection on bundle fetch.
        with patch.object(ota, "CONFIG", config), \
                patch.object(ota, "allowed_modules", return_value={MODULE}), \
                patch.object(ota, "catalog", return_value=("https://publisher.invalid", {MODULE: catalog_entry})), \
                patch.object(ota, "get", side_effect=URLError("simulated lost connection")) as fetch, \
                patch.object(rt, "safe_mode", return_value=False):
            self.assertIn("update deferred:", self.cli("ota", "apply", "--automatic"))
            fetch.assert_called_once_with("https://publisher.invalid/bundles/" + "a" * 64 + ".lmod",
                                          catalog_entry["size"])
        self.assert_old_generations_and_state()
        self.assertEqual(list(self.store.directory.glob(".upgrade-*")), [])


if __name__ == "__main__":
    unittest.main()
