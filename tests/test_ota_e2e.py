"""Signed OTA integration test for the in-tree, isolated runtime-demo module.

Uses real .lmod building, Ed25519 signing/verification, and on-disk exchange.
HTTPS transport, host identity/ownership (only when unprivileged), package
metadata, and systemd state are substituted so the test cannot change the host or use the network.
"""
from argparse import Namespace
from contextlib import ExitStack, redirect_stdout
from functools import partial
from io import StringIO
import importlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "lpkg"))
ota = importlib.import_module("ota")
runtime = importlib.import_module("runtime")


class SignedDemoModuleTest(unittest.TestCase):
    def test_signed_automatic_upgrade_rollback_and_persistent_data(self):
        module_id = "runtime-demo"
        demo = REPO / "lpkg/examples" / module_id
        origin = "https://ota.lunara.invalid/first-party"
        automatic = Namespace(ota_action="apply", automatic=True, id=None)

        with tempfile.TemporaryDirectory() as work, ExitStack() as stack:
            root = Path(work)
            config = root / "etc/lunara/module-ota"
            config.mkdir(parents=True)
            allowlist = config / "allowed-modules"
            allowlist.write_text("# Nothing enrolled\n")
            (config / "origin").write_text(origin + "\n")

            key = root / "test-only.pem"
            subprocess.run(["/usr/bin/openssl", "genpkey", "-algorithm", "ED25519",
                            "-out", str(key)], check=True)
            subprocess.run(["/usr/bin/openssl", "pkey", "-in", str(key), "-pubout",
                            "-out", str(config / "publisher.pem")], check=True)

            v1 = root / "demo-1.lmod"
            self.run_lpkg_tool("build-module.py", demo, v1)
            source2 = root / "demo-v2"
            shutil.copytree(demo, source2)
            manifest_path = source2 / "module.json"
            manifest = json.loads(manifest_path.read_text())
            manifest["version"] = "2.0.0"
            manifest_path.write_text(json.dumps(manifest))
            with (source2 / "bin/worker").open("a") as worker:
                worker.write("\n# Demo OTA integration fixture: second version.\n")
            v2 = root / "demo-2.lmod"
            self.run_lpkg_tool("build-module.py", source2, v2)
            snapshot = root / "snapshot"
            self.run_lpkg_tool("publish-ota.py", "--key", key, "--output", snapshot, v2)

            # Some test hosts use a standalone Python without a python3 DEB.
            # Model the demo's explicit dependency; leave compatibility logic real.
            packages = {"python3": "3.12.3-0ubuntu2"}
            stack.enter_context(patch.object(runtime, "installed_version", side_effect=packages.get))
            store = runtime.Store(root / "var/lib/lunara/modules", root / "units")
            store.install(v1)
            worker_path = store.directory / module_id / "bin/worker"
            data = root / "var/lib/lunara-runtime" / module_id
            data.mkdir(parents=True)
            data_file = data / "retained.txt"
            data_file.write_bytes(b"persisted before upgrade\n")
            data_inode = data_file.stat().st_ino

            # Pass the temp configuration to the real parser/verifier, whose
            # default arguments otherwise point to the running host's /etc.
            stack.enter_context(patch.object(ota, "CONFIG", config))
            stack.enter_context(patch.object(ota, "allowed_modules",
                                            partial(ota.allowed_modules, config)))
            stack.enter_context(patch.object(ota, "catalog", partial(ota.catalog, config)))
            if os.geteuid() != 0:
                stack.enter_context(patch.object(runtime, "require_root"))
                stack.enter_context(patch.object(ota, "trusted", side_effect=lambda d, n: d / n))
            stack.enter_context(patch.object(runtime, "safe_mode", return_value=False))
            state = stack.enter_context(patch.object(runtime, "unit_state", return_value={
                "ActiveState": "inactive", "UnitFileState": "disabled"}))

            served = {origin + "/index.json": snapshot / "index.json",
                      origin + "/index.sig": snapshot / "index.sig"}
            for bundle in (snapshot / "bundles").iterdir():
                served[origin + "/bundles/" + bundle.name] = bundle

            def fetch(url, maximum):
                self.assertIn(url, served, "unexpected fetch")
                payload = served[url].read_bytes()
                self.assertLessEqual(len(payload), maximum)
                return payload

            transport = stack.enter_context(patch.object(ota, "get", side_effect=fetch))

            with redirect_stdout(StringIO()) as output:
                ota.execute(store, automatic)
            self.assertIn("No installed modules enrolled", output.getvalue())
            transport.assert_not_called()
            self.assertEqual(store.get(module_id)["version"], "1.0.0")
            self.assertFalse(store.previous_path(module_id).exists())

            allowlist.write_text(module_id + "\n")
            catalog = snapshot / "index.json"
            original = catalog.read_bytes()
            catalog.write_bytes(original[:-1] + b" ")
            with self.assertRaisesRegex(ota.Error, "signature verification failed"):
                ota.execute(store, automatic)
            self.assertEqual(store.get(module_id)["version"], "1.0.0")
            self.assertFalse(store.previous_path(module_id).exists())
            catalog.write_bytes(original)

            # The real quiescence check should defer an enrolled running module.
            state.return_value = {"ActiveState": "active", "UnitFileState": "disabled"}
            transport.reset_mock()
            with redirect_stdout(StringIO()) as output:
                ota.execute(store, automatic)
            self.assertIn("stop module before modifying it", output.getvalue())
            self.assertEqual([call.args[0] for call in transport.call_args_list],
                             [origin + "/index.json", origin + "/index.sig"])
            self.assertEqual(store.get(module_id)["version"], "1.0.0")
            state.return_value = {"ActiveState": "inactive", "UnitFileState": "disabled"}

            with redirect_stdout(StringIO()) as output:
                ota.execute(store, automatic)
            self.assertIn("2.0.0 installed; previous version retained", output.getvalue())
            self.assertEqual(store.get(module_id)["version"], "2.0.0")
            self.assertEqual(store.previous(module_id)["version"], "1.0.0")
            self.assertEqual(worker_path.read_bytes(), (source2 / "bin/worker").read_bytes())
            self.assertEqual(data_file.read_bytes(), b"persisted before upgrade\n")
            self.assertEqual(data_file.stat().st_ino, data_inode)

            data_file.write_bytes(b"state written by the newer version\n")
            self.assertEqual(store.rollback(module_id)["version"], "1.0.0")
            self.assertEqual(store.get(module_id)["version"], "1.0.0")
            self.assertEqual(store.previous(module_id)["version"], "2.0.0")
            self.assertEqual(worker_path.read_bytes(), (demo / "bin/worker").read_bytes())
            self.assertEqual(data_file.read_bytes(), b"state written by the newer version\n")
            self.assertEqual(data_file.stat().st_ino, data_inode)

            transport.reset_mock()
            with redirect_stdout(StringIO()) as output:
                ota.execute(store, automatic)
            self.assertIn("a rollback was performed", output.getvalue())
            self.assertEqual([call.args[0] for call in transport.call_args_list],
                             [origin + "/index.json", origin + "/index.sig"])
            self.assertEqual(store.get(module_id)["version"], "1.0.0")

    @staticmethod
    def run_lpkg_tool(script, *args):
        subprocess.run([sys.executable, str(REPO / "lpkg" / script), *map(str, args)],
                       check=True)


if __name__ == "__main__":
    unittest.main()
