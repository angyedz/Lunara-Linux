"""Contract tests for the diskless Calamares application fixture."""
import importlib.util
import json
from pathlib import Path
import shutil
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

FIXTURE = Path(__file__).resolve().parents[1] / "installer/calamares-preview"
spec = importlib.util.spec_from_file_location("calamares_probe", FIXTURE / "probe.py")
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)


class CalamaresPreviewTests(unittest.TestCase):
    def test_committed_fixture_is_welcome_only_and_explicitly_labeled(self):
        probe.validate_preview(FIXTURE / "config")

    def test_fixture_refuses_added_jobs_or_network_probe(self):
        with tempfile.TemporaryDirectory() as work:
            config = Path(work) / "config"
            shutil.copytree(FIXTURE / "config", config)
            settings = config / "settings.conf"
            original = settings.read_text()
            modified = json.loads(original)
            modified["sequence"].append({"exec": ["partition"]})
            settings.write_text(json.dumps(modified))
            with self.assertRaisesRegex(RuntimeError, "packaged welcome view"):
                probe.validate_preview(config)
            settings.write_text(original)
            welcome = config / "modules/welcome.conf"
            modified = json.loads(welcome.read_text())
            modified["requirements"]["check"].append("internet")
            welcome.write_text(json.dumps(modified))
            with self.assertRaisesRegex(RuntimeError, "network requirement"):
                probe.validate_preview(config)

    def test_exact_brand_title_avoids_generic_calamares_window_false_positive(self):
        self.assertIsNone(probe.window_id('   0x1234 "Generic Installer": ()'))
        self.assertIsNone(probe.window_id('   0x1234 "Lunara (UI preview only) Installer error": ()'))
        self.assertEqual(probe.window_id(
            '   0x1234 "Generic Installer": ()\n   0xa92 "Lunara (UI preview only) Installer": ()'
        ), "0xa92")

    def test_refuses_any_block_device_instead_of_inspecting_target_contents(self):
        with patch.object(probe.os, "walk", return_value=[("/dev", [], ["vda"])]), \
                patch.object(probe.Path, "stat", return_value=SimpleNamespace(st_mode=stat.S_IFBLK)):
            with self.assertRaisesRegex(RuntimeError, "refuses all block devices"):
                probe.inspect_isolation(Path("/dev"))


if __name__ == "__main__":
    unittest.main()
