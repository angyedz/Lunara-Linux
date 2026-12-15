"""Read-only CLI and desktop entry tests for first-use profile guidance."""

from configparser import ConfigParser
from contextlib import redirect_stdout
import importlib.util
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


DIR = Path(__file__).resolve().parents[1] / "lpkg"
SCRIPT = DIR / "lpkg.py"
SPEC = importlib.util.spec_from_file_location("lpkg_onboarding_fixture", SCRIPT)
LPKG = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(LPKG)


class OnboardingTests(unittest.TestCase):
    def cli(self, *args):
        with tempfile.TemporaryDirectory() as work:
            result = subprocess.run(
                [sys.executable, str(SCRIPT), "onboard", *args],
                cwd=work, env={**os.environ, "HOME": work, "XDG_CONFIG_HOME": work},
                capture_output=True, text=True, timeout=4,
            )
            self.assertEqual(list(Path(work).iterdir()), [])
            return result

    def test_noninteractive_first_launch_offers_two_choices_and_exits(self):
        result = self.cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Ready to use", result.stdout)
        self.assertIn("Let me build my system", result.stdout)
        self.assertIn("Nothing is installed", result.stdout)
        self.assertNotIn("Review 1 or 2", result.stdout)

    def test_ready_profile_shows_exact_desktop_delta_without_native_changes(self):
        result = self.cli("ready-to-use")
        self.assertEqual(result.returncode, 0, result.stderr)
        selected = result.stdout.split("Extra native packages compared with the base:\n", 1)[1]
        selected = selected.split("Inspect the full selection:", 1)[0].split()
        catalog = LPKG.profiles(DIR / "profiles.json")
        self.assertEqual(selected, [p for p in catalog["ready-to-use"] if p not in catalog["base"]])
        self.assertIn("lpkg profile plan ready-to-use", result.stdout)
        self.assertIn("LMR modules are optional", result.stdout)

    def test_build_my_system_shows_native_base_without_removing_kde(self):
        result = self.cli("build-my-system")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("does not remove a desktop", result.stdout)
        selected = result.stdout.split("Base native packages:\n", 1)[1]
        selected = selected.split("Inspect the full selection:", 1)[0].split()
        catalog = LPKG.profiles(DIR / "profiles.json")
        self.assertEqual(selected, catalog["base"])
        self.assertNotIn("plasma-desktop", selected)
        self.assertIn("lpkg profile plan build-my-system", result.stdout)

    def test_menu_never_dispatches_apt_or_modules_even_after_reviewing_both(self):
        with patch.object(LPKG.sys.stdin, "isatty", return_value=True), \
                patch("builtins.input", side_effect=["2", "1", ""]) as enter, \
                patch.object(LPKG, "apt_install") as apt, \
                patch.object(LPKG, "package_lock") as lock, \
                patch.object(LPKG, "dispatch_engine") as engine, \
                redirect_stdout(io.StringIO()) as stdout:
            LPKG.onboard()
        self.assertEqual(enter.call_count, 3)
        apt.assert_not_called()
        lock.assert_not_called()
        engine.assert_not_called()
        self.assertIn("Base native packages:", stdout.getvalue())
        self.assertIn("Extra native packages", stdout.getvalue())

    def test_desktop_entry_opens_unprivileged_onboarding_not_an_autostart(self):
        config = ConfigParser(interpolation=None)
        config.read(DIR / "org.lunara.Welcome.desktop")
        entry = config["Desktop Entry"]
        self.assertEqual(entry["Exec"], "/usr/bin/lpkg onboard")
        self.assertEqual(entry["TryExec"], "/usr/bin/lpkg")
        self.assertTrue(entry.getboolean("Terminal"))
        self.assertNotIn("X-GNOME-Autostart-enabled", entry)

    def test_unknown_profile_refused_while_mismatched_catalog_is_not_relabelled(self):
        self.assertNotEqual(self.cli("development").returncode, 0)
        with self.assertRaisesRegex(LPKG.Error, "consistent base"):
            LPKG.onboarding_plan({"base": ["base"], "ready-to-use": ["base"]}, "ready-to-use")
