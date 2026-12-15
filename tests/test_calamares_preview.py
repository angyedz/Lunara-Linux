"""Contract tests for the diskless Calamares application fixture."""
import importlib.util
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
import signal
import stat
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, call, patch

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

class CalamaresLiveProfileTests(unittest.TestCase):
    def setUp(self):
        self.live = FIXTURE.parent / "calamares-live/config"
        self.log = "\n".join((probe.READY_LOG, "STARTUP: loadModules for all modules done",
                               "1 view steps loaded.", 'ViewModule "welcome@welcome" loading complete.'))

    def test_exact_native_preview_has_no_storage_code_or_network_opt_in(self):
        probe.validate_live(self.live)

    def test_rejects_jobs_extra_module_geoip_and_unlabeled_branding(self):
        for filename, key, value in (
            ("settings.conf", "sequence", [{"show": ["welcome"]}, {"exec": ["partition"]}]),
            ("settings.conf", "sequence", [{"show": ["welcome", "partition"]}]),
            ("modules/welcome.conf", "geoip", {"style": "json", "url": "https://example.invalid"}),
            ("branding/lunara-live/branding.desc", "navigation", "widget"),
            ("branding/lunara-live/branding.desc", "uploadServer", {"type": "fiche"}),
        ):
            with self.subTest(key=key, value=value), tempfile.TemporaryDirectory() as work:
                config = Path(work) / "config"
                shutil.copytree(self.live, config)
                path = config / filename
                data = json.loads(path.read_text())
                data[key] = value
                path.write_text(json.dumps(data))
                with self.assertRaises(RuntimeError):
                    probe.validate_live(config)

    def test_requires_exact_window_and_one_native_view_before_capture(self):
        self.assertTrue(probe.live_module_loaded(self.log))
        for log in ("", self.log.replace("1 view steps", "2 view steps"),
                    self.log + "\nSTARTUP: failed modules are"):
            self.assertFalse(probe.live_module_loaded(log))
        with tempfile.TemporaryDirectory() as work:
            log = Path(work) / "calamares.log"
            log.write_text(self.log)
            tree = f'   0xa92 "{probe.LIVE_TITLE}": ()'
            with patch.object(probe, "try_read", side_effect=[tree, "Map State: IsViewable"]):
                self.assertTrue(probe.verify_window({}, log, live=True))
            with patch.object(probe, "try_read", return_value=f'   0xa92 "{probe.TITLE}": ()'):
                self.assertFalse(probe.verify_window({}, log, live=True))


class CalamaresStartupTests(unittest.TestCase):
    def test_child_exit_is_reported_without_waiting(self):
        child = Mock()
        child.poll.return_value = 19
        read = Mock()
        with self.assertRaisesRegex(RuntimeError, r"Xvfb exited before readiness .*19"):
            probe.wait_ready("Xvfb", child, read, 12)
        read.assert_not_called()

    def test_readiness_failure_is_bounded_and_reports_its_stage(self):
        child = Mock()
        child.poll.return_value = None
        with patch.object(probe.time, "monotonic", side_effect=[100, 101, 112]), \
                patch.object(probe.time, "sleep") as pause:
            with self.assertRaisesRegex(RuntimeError, "D-Bus did not become ready in 12s"):
                probe.wait_ready("D-Bus", child, lambda: False, 12)
        pause.assert_called_once_with(0.25)

    def test_ready_stage_is_delivered_after_probe(self):
        child = Mock()
        child.poll.return_value = None
        output = StringIO()
        with redirect_stdout(output):
            probe.wait_ready("Xvfb", child, lambda: True, 12)
        self.assertIn("[calamares-ui] Xvfb ready", output.getvalue())

    def test_child_cleanup_escalates_to_kill_with_limits(self):
        child = Mock(pid=1234)
        child.poll.return_value = None
        child.wait.side_effect = [subprocess.TimeoutExpired("Xvfb", 3), 0]
        with patch.object(probe.os, "killpg") as stop:
            probe.stop_child(child)
        self.assertEqual(stop.call_args_list, [call(1234, signal.SIGTERM), call(1234, signal.SIGKILL)])
        self.assertEqual(child.wait.call_args_list, [call(timeout=3), call(timeout=3)])

    def test_window_probe_requires_upstream_readiness_log_and_viewable_window(self):
        tree = '   0xa92 "Lunara (UI preview only) Installer": ()'
        with tempfile.TemporaryDirectory() as work:
            log = Path(work) / "app.log"
            log.write_text("starting")
            with patch.object(probe, "try_read", return_value=tree) as read:
                self.assertFalse(probe.verify_window({}, log))
                read.assert_called_once()
            log.write_text(probe.READY_LOG)
            with patch.object(probe, "try_read", side_effect=[tree, "Map State: IsUnMapped"]):
                self.assertFalse(probe.verify_window({}, log))
            with patch.object(probe, "try_read", side_effect=[tree, "Map State: IsViewable"]):
                self.assertTrue(probe.verify_window({}, log))


class CalamaresNativePrewriteTests(unittest.TestCase):
    def setUp(self):
        self.native = FIXTURE.parent / "calamares-write"
        self.log = "\n".join(
            [probe.READY_LOG, "STARTUP: loadModules for all modules done", "5 view steps loaded."]
            + [f'ViewModule "{name}@{name}" loading complete.' for name in probe.NATIVE_VIEWS]
        )

    def test_native_candidate_is_the_exact_blocked_profile(self):
        probe.validate_native(self.native / "config", self.native / "jobs")

    def test_fixture_refuses_added_native_write_job(self):
        with tempfile.TemporaryDirectory() as work:
            config = Path(work) / "config"
            shutil.copytree(self.native / "config", config)
            path = config / "settings.conf"
            settings = json.loads(path.read_text())
            settings["sequence"][-1]["exec"].append("partition")
            path.write_text(json.dumps(settings))
            with self.assertRaisesRegex(RuntimeError, "blocked pre-write"):
                probe.validate_native(config, self.native / "jobs")

    def test_native_proof_rejects_welcome_only_or_failed_module_load(self):
        self.assertTrue(probe.native_modules_loaded(self.log))
        for log in (
            self.log.replace('ViewModule "partition@partition" loading complete.', ""),
            self.log.replace("5 view steps loaded.", "4 view steps loaded."),
            self.log + "\nSTARTUP: failed modules are (fixture)",
        ):
            with self.subTest(log=log):
                self.assertFalse(probe.native_modules_loaded(log))

    def test_native_window_needs_correct_brand_mapping_and_loader_evidence(self):
        with tempfile.TemporaryDirectory() as work:
            log = Path(work) / "native.log"
            log.write_text(self.log)
            welcome_tree = f'   0xa92 "{probe.TITLE}": ()'
            native_tree = f'   0xa92 "{probe.NATIVE_TITLE}": ()'
            with patch.object(probe, "try_read", return_value=welcome_tree):
                self.assertFalse(probe.verify_window({}, log, native=True))
            with patch.object(probe, "try_read", side_effect=[native_tree, "Map State: IsViewable"]):
                self.assertTrue(probe.verify_window({}, log, native=True))


if __name__ == "__main__":
    unittest.main()
