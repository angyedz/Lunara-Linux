from datetime import datetime, timedelta, timezone
import importlib
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lpkg"))
runtime = importlib.import_module("runtime")
apt_guard = importlib.import_module("apt_guard")
ota = importlib.import_module("ota")
module_api = importlib.import_module("module_api")


def manifest(version):
    return {"schema": 1, "kind": "runtime-module", "id": "test-module", "name": "Test",
            "version": version, "mode": "isolated", "entrypoint": "bin/worker",
            "packages": ["python3"], "package_versions": {"python3": {"min": "3.10", "before": "4"}}}


def bundle(obj):
    memory = BytesIO()
    with ZipFile(memory, "w") as archive:
        archive.writestr("module.json", json.dumps(obj))
        archive.writestr("bin/worker", "#!/bin/sh\nexit 0\n")
    return memory.getvalue()


class PlatformTest(unittest.TestCase):
    def test_debian_bounds(self):
        obj = runtime.validate(manifest("1.0"))
        self.assertTrue(runtime.compatible(obj, "python3", "3.12.2-1ubuntu1"))
        self.assertFalse(runtime.compatible(obj, "python3", "3.10~rc1"))
        self.assertFalse(runtime.compatible(obj, "python3", "4"))
        self.assertFalse(runtime.compatible(obj, "python3", None))
        obj["package_versions"]["bad"] = {"min": "1"}
        with self.assertRaises(runtime.Error):
            runtime.validate(obj)

    @patch.object(apt_guard.subprocess, "check_output", return_value="amd64\n")
    def test_apt_simulated_removal_and_versions(self, _arch):
        apt = ["/usr/bin/apt-get", "--no-remove", "install", "--", "python3"]
        for line, allowed in [
            ("Inst python3 [3.11] (3.12.1 Ubuntu [amd64])", True),
            ("Inst python3:amd64 [3.11] (4.0 Ubuntu [amd64])", False),
            ("Remv python3 [3.11]", False),
            ("Inst curl [1] (2 Ubuntu [amd64])", True),
            ("Inst python3:i386 [3.11] (4 Ubuntu [i386])", True),
        ]:
            with self.subTest(line=line), patch.object(apt_guard.subprocess, "run",
                    wraps=subprocess.run) as invoke:
                def run(args, **kw):
                    if args[0] == apt[0]:
                        self.assertEqual(args, [apt[0], "-s", *apt[1:]])
                        return subprocess.CompletedProcess(args, 0, stdout=line)
                    return original(args, **kw)
                # Retain actual dpkg Debian comparison when the APT simulation is mocked.
                original = invoke._mock_wraps
                invoke.side_effect = run
                if allowed:
                    apt_guard.check_plan(apt, [manifest("1.0")])
                else:
                    with self.assertRaises(runtime.Error):
                        apt_guard.check_plan(apt, [manifest("1.0")])

    def test_signed_publish_update_and_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            private, pub = directory / "private.pem", directory / "public.pem"
            subprocess.run(["openssl", "genpkey", "-algorithm", "ED25519", "-out", str(private)], check=True)
            subprocess.run(["openssl", "pkey", "-in", str(private), "-pubout", "-out", str(pub)], check=True)
            v1, v2 = directory / "v1.lmod", directory / "v2.lmod"
            v1.write_bytes(bundle(manifest("1.0")))
            v2.write_bytes(bundle(manifest("2.0")))
            snapshot = directory / "snapshot"
            subprocess.run([sys.executable, str(ROOT / "lpkg/publish-ota.py"), "--key", str(private),
                            "--output", str(snapshot), str(v2)], check=True)
            raw = (snapshot / "index.json").read_bytes()
            sig = (snapshot / "index.sig").read_bytes()
            ota.verify(pub, raw, sig)
            with self.assertRaises(ota.Error):
                ota.verify(pub, raw + b" ", sig)
            entry = ota.parse(raw)["test-module"]
            with self.assertRaises(ota.Error):
                ota.parse(raw, now=datetime.now(timezone.utc) + timedelta(days=8))
            store = runtime.Store(directory / "installed", directory / "units")
            with patch.object(runtime, "missing_packages", return_value=[]), \
                 patch.object(store, "assert_quiescent"):
                store.install(v1)
                with patch.object(ota, "get", return_value=v2.read_bytes() + b"x"):
                    with self.assertRaisesRegex(ota.Error, "digest or length"):
                        ota.update(store, "https://example.org", store.get("test-module"), entry)
                with patch.object(ota, "get", return_value=v2.read_bytes()):
                    stale = {**entry, "version": "3.0"}
                    with self.assertRaisesRegex(runtime.Error, "bundle identity"):
                        ota.update(store, "https://example.org", store.get("test-module"), stale)
                    obj = ota.update(store, "https://example.org", store.get("test-module"), entry)
                self.assertEqual(obj["version"], "2.0")
                self.assertEqual(store.rollback("test-module")["version"], "1.0")

    def test_bad_settings_descriptor_rejected_at_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            path = directory / "bad.lmod"
            path.write_bytes(bundle(manifest("1.0")))
            with ZipFile(path, "a") as archive:
                archive.writestr("config/settings.json", '{"schema":1,"title":"Test","command":"sh"}')
            store = runtime.Store(directory / "store", directory / "units")
            with self.assertRaisesRegex(runtime.Error, "Settings integration schema"):
                store.install(path)
            self.assertEqual(store.entries(), [])
        with patch.object(runtime, "safe_mode", return_value=True):
            self.assertEqual(module_api.settings(runtime.Store()), {"schema": 1, "extensions": []})


if __name__ == "__main__":
    unittest.main()
