from contextlib import redirect_stdout
from io import StringIO
import importlib
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lpkg"))
runtime = importlib.import_module("runtime")


class ModuleDoctorTests(unittest.TestCase):
    def test_public_cli_reports_current_boot_without_contacting_systemd(self):
        flag = "lunara.modules=off" in Path("/proc/cmdline").read_text().split()
        result = subprocess.run(
            [sys.executable, str(ROOT / "lpkg/lpkg.py"), "module", "doctor", "--json"],
            check=True, capture_output=True, text=True,
        )
        self.assertEqual(json.loads(result.stdout), {
            "schema": 1,
            "recovery_mode": flag,
            "module_launch_blocked_by_recovery": flag,
            "ota_apply_blocked_by_recovery": flag,
            "settings_cards_hidden_by_recovery": flag,
        })

    def test_recovery_report_does_not_open_store_if_no_module_requested(self):
        store = Mock(spec=runtime.Store)
        with patch.object(runtime, "safe_mode", return_value=True):
            report = runtime.doctor(store)
        output = StringIO()
        with redirect_stdout(output):
            runtime.print_doctor(report)
        self.assertIn("recovery (lunara.modules=off)", output.getvalue())
        self.assertIn("OTA apply are blocked", output.getvalue())
        self.assertEqual(store.mock_calls, [])

    def test_packages_and_previous_version_in_doctor_entry_point(self):
        store = Mock(spec=runtime.Store)
        store.get.return_value = {
            "id": "runtime-demo", "version": "2.0.0", "mode": "isolated",
            "packages": ["python3", "curl", "git"],
            "package_versions": {"python3": {"min": "3.10", "before": "4"}},
        }
        store.previous.return_value = {"version": "1.0.0"}
        store.previous_path.return_value.exists.return_value = True
        installed = {"python3": "4.0", "curl": None, "git": "1:2.48"}
        output = StringIO()
        with patch.object(runtime, "Store", return_value=store), \
                patch.object(runtime, "safe_mode", return_value=False), \
                patch.object(runtime, "installed_version", side_effect=installed.__getitem__), \
                patch.object(runtime, "ctl", side_effect=AssertionError("systemd was contacted")), \
                patch.object(sys, "argv", ["lpkg module", "doctor", "runtime-demo", "--json"]), \
                redirect_stdout(output):
            runtime.main()
        row = json.loads(output.getvalue())["module"]
        self.assertEqual((row["id"], row["version"], row["previous_version"]),
                         ("runtime-demo", "2.0.0", "1.0.0"))
        self.assertEqual([pkg["status"] for pkg in row["packages"]],
                         ["incompatible", "missing", "ok"])
        self.assertEqual(row["packages"][0]["required"], {"min": "3.10", "before": "4"})

    def test_missing_module_does_not_appear_healthy(self):
        store = Mock(spec=runtime.Store)
        store.get.side_effect = runtime.Error("runtime module not installed: unknown")
        with self.assertRaisesRegex(runtime.Error, "not installed"):
            runtime.doctor(store, "unknown")


if __name__ == "__main__":
    unittest.main()
