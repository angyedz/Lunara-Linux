import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "appearance", ROOT / "desktop/preview/verify-appearance.py")
appearance = importlib.util.module_from_spec(spec)
spec.loader.exec_module(appearance)


class AppearanceGateTests(unittest.TestCase):
    def fixture(self, signals=True, gtk=True):
        self.events = []
        self.calls = []
        self.preference = appearance.DARK
        self.gtk = "prefer-dark"
        def apply(name):
            self.calls.append(name)
            dark = name == "LunaraDark"
            self.preference = appearance.DARK if dark else appearance.LIGHT
            if signals:
                self.events.append(self.preference)
            if gtk:
                self.gtk = "prefer-dark" if dark else "prefer-light"
        return lambda: self.preference, self.events, lambda: self.gtk, apply

    def test_requires_distinct_dark_light_dark_state_and_signal(self):
        appearance.verify(*self.fixture(), lambda: None)
        self.assertEqual(self.calls, ["LunaraLight", "LunaraDark"])

    def test_missing_portal_signal_or_stale_gtk_is_a_failure_and_restores_dark(self):
        for signals, gtk in [(False, True), (True, False)]:
            with self.subTest(signals=signals, gtk=gtk):
                with self.assertRaises(RuntimeError):
                    appearance.verify(*self.fixture(signals, gtk), lambda: None, timeout=0.01)
                self.assertEqual(self.calls, ["LunaraLight", "LunaraDark"])

    def test_selects_kde_settings_portal_without_overriding_other_portals(self):
        config = (ROOT / "desktop/preview/kde-portals.conf").read_text()
        self.assertIn("org.freedesktop.impl.portal.Settings=kde", config)
        self.assertIn("default=kde;gtk;", config)
        lines = (ROOT / "config/desktop-packages.list").read_text().splitlines()
        for pkg in ("xdg-desktop-portal", "xdg-desktop-portal-kde", "kde-config-gtk-style",
                    "breeze-gtk-theme", "dconf-gsettings-backend"):
            self.assertIn(pkg, lines)
