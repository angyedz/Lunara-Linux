import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("lpkg", ROOT / "lpkg/lpkg.py")
lpkg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lpkg)


class TestLpkg(unittest.TestCase):
    def setUp(self):
        self.registry = lpkg.Registry(ROOT / "lpkg/registry.json")

    def test_profiles_match_iso(self):
        def read(name):
            return set((ROOT / "config" / name).read_text().split())
        for profile, expected in (
            ("base", read("packages.list")),
            ("ready-to-use", read("packages.list") | read("desktop-packages.list")),
        ):
            chosen = lpkg.resolve(self.registry, {}, self.registry.profiles[profile])
            self.assertEqual(set(lpkg.packages(chosen)), expected)

    def test_dependency_closure(self):
        chosen = lpkg.resolve(self.registry, {}, ["audio", "development"])
        self.assertEqual(set(chosen), {"core", "network", "graphics", "desktop-plasma",
                                      "audio", "development"})
        self.assertEqual(len(lpkg.packages(chosen)), len(set(lpkg.packages(chosen))))

    def test_bad_manifest(self):
        original = self.registry.get("development")["manifest"]
        for changes in ({"packages": ["--allow-unauthenticated"]},
                        {"packages": ["https://example.com/a.deb"]},
                        {"packages": ["git", "git"]},
                        {"packages": ["foo*"]}, {"script": "echo bad"}):
            with self.subTest(changes=changes), self.assertRaises(lpkg.Error):
                lpkg.manifest(original | changes)
        with self.assertRaises(lpkg.Error):
            lpkg.strict_json(b'{"id":"a","id":"b"}')

    def test_conflict_cycle(self):
        original = self.registry.entries["development"]["manifest"]
        for change in ({"requires": ["office"]}, {"conflicts": ["office"]}):
            self.registry.entries["development"]["manifest"] = original | change
            self.registry.entries["office"]["manifest"]["requires"] = ["development"]
            with self.assertRaises(lpkg.Error):
                lpkg.resolve(self.registry, {}, ["development", "office"])

    def test_safe_removal(self):
        state = lpkg.resolve(self.registry, {}, ["audio", "development"])
        for key in ("core", "desktop-plasma"):
            with self.assertRaises(lpkg.Error):
                lpkg.remove_module(state, key)
        self.assertNotIn("development", lpkg.remove_module(state, "development"))
        self.assertIn("core", lpkg.remove_module(state, "development"))

    def test_apt_command_and_unknown_package(self):
        with patch.object(lpkg, "apt_names", return_value={"git"}), patch.object(lpkg, "run") as run:
            lpkg.apt_install(["git"], simulate=True)
            run.assert_called_once_with([lpkg.APT, "-s", "--no-remove", "install", "--", "git"])
            with self.assertRaises(lpkg.Error):
                lpkg.apt_install(["g.t"])

    def test_state_only_committed_after_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = lpkg.State(Path(tmp))
            with patch.object(lpkg, "root"), patch.object(lpkg, "apt_install", side_effect=lpkg.Error("fail")):
                with self.assertRaises(lpkg.Error):
                    lpkg.module_install(self.registry, store, ["development"])
                self.assertEqual(store.read(), {})
            with patch.object(lpkg, "root"), patch.object(lpkg, "apt_install"), patch.object(lpkg, "installed", return_value=True):
                lpkg.module_install(self.registry, store, ["development"])
                self.assertEqual(set(store.read()), {"core", "development"})
                with store.lock():
                    store.write(lpkg.remove_module(store.read(), "development"))
                self.assertEqual(set(store.read()), {"core"})

    def test_remote_digest_mismatch(self):
        self.registry.entries["remote"] = {"channel": "community", "protected": False,
                                           "repository": "example/remote", "commit": "a"*40,
                                           "sha256": "b"*64}
        with patch.object(lpkg.urllib.request, "build_opener") as opener:
            opener.return_value.open.return_value.__enter__.return_value.read.return_value = b"{}"
            with self.assertRaisesRegex(lpkg.Error, "digest mismatch"):
                self.registry.get("remote")


if __name__ == "__main__":
    unittest.main()
