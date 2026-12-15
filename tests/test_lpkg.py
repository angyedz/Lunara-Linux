import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import sys

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("lpkg", ROOT / "lpkg/lpkg.py")
lpkg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lpkg)


class TestLpkg(unittest.TestCase):
    def test_profiles_match_iso(self):
        catalog = lpkg.profiles(ROOT / "lpkg/profiles.json")
        base = set((ROOT / "config/packages.list").read_text().split())
        desktop = set((ROOT / "config/desktop-packages.list").read_text().split())
        self.assertEqual(set(catalog["base"]), base)
        self.assertEqual(set(catalog["ready-to-use"]), base | desktop)
        self.assertEqual(set(catalog["build-my-system"]), base)

    def test_invalid_packages(self):
        for items in (["--allow-unauthenticated"], ["https://example.com/a.deb"],
                      ["git", "git"], ["foo*"]):
            with self.assertRaises(lpkg.Error):
                lpkg.package_names(items)

    def test_apt_command_and_unknown_package(self):
        with patch.object(lpkg, "run") as run:
            run.return_value = "git\n"
            lpkg.apt_install(["git"], simulate=True)
            run.assert_called_with([lpkg.APT, "-s", "--no-remove", "install", "--", "git"])
            with self.assertRaises(lpkg.Error):
                lpkg.apt_install(["g.t"])

    def test_targeted_upgrade(self):
        with patch.object(lpkg, "run", return_value="git\n"), patch.object(lpkg, "apt_apply") as run, patch.object(lpkg, "installed", return_value=True):
            lpkg.apt_install(["git"], only_upgrade=True)
            run.assert_called_with([lpkg.APT, "--only-upgrade", "--no-remove", "install", "--", "git"])
        with patch.object(lpkg, "run", return_value="git\n"), patch.object(lpkg, "installed", return_value=False):
            with self.assertRaises(lpkg.Error):
                lpkg.apt_install(["git"], only_upgrade=True)

    def test_apt_update_requires_all_sources_to_refresh(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            with patch.object(lpkg, "require_root"), \
                 patch.object(lpkg, "package_lock", side_effect=lambda: lock(directory)), \
                 patch.object(lpkg, "run", side_effect=subprocess.CalledProcessError(100, lpkg.APT)) as run, \
                 patch.object(sys, "argv", ["lpkg", "update"]):
                with self.assertRaises(subprocess.CalledProcessError):
                    lpkg.main()
                run.assert_called_once_with([lpkg.APT, "-o", "APT::Update::Error-Mode=any", "update"])

    def test_profile_catalog_has_no_module_registration(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            with patch.object(lpkg, "profiles", return_value={"development": ["git"]}), \
                 patch.object(lpkg, "require_root"), \
                 patch.object(lpkg, "package_lock", side_effect=lambda: lock(directory)), \
                 patch.object(lpkg, "apt_install") as install, \
                 patch.object(sys, "argv", ["lpkg", "profile", "install", "development"]):
                lpkg.main()
                install.assert_called_once_with(["git"], yes=False)
            self.assertFalse((directory / "modules.json").exists())

    def test_module_commands_dispatch_to_real_runtime(self):
        for argv in (["module", "list"], ["runtime", "list"], ["module", "runtime", "list"]):
            with patch.object(sys, "argv", ["lpkg"] + argv), \
                 patch.object(lpkg, "dispatch_engine", side_effect=SystemExit) as dispatch:
                with self.assertRaises(SystemExit):
                    lpkg.main()
                dispatch.assert_called_once_with("runtime.py", ["list"])


# Capture the original context manager before the test patches it.
lock = lpkg.package_lock

if __name__ == "__main__":
    unittest.main()
