import importlib.util
import tempfile
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("extensions", ROOT / "lpkg/extensions.py")
ext = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ext)


class Extensions(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.store = ext.Store(self.root / "state")
        self.module = ext.validate(ext.load(ROOT / "lpkg/examples/network-priority.json"))

    def write(self, enabled):
        with self.store.lock():
            self.store.write({self.module["id"]: {"enabled": enabled, "manifest": self.module}})

    def test_enable_disable_and_safe_mode(self):
        output = self.root / "generator"
        self.write(True)
        ext.generate(self.store, output, "quiet")
        path = output / "NetworkManager.service.d/80-lunara-network-priority-demo.conf"
        self.assertIn("Nice=5", path.read_text())
        ext.generate(self.store, self.root / "safe", "quiet lunara.modules=off")
        self.assertFalse((self.root / "safe").exists())
        self.write(False)
        ext.generate(self.store, self.root / "disabled", "quiet")
        self.assertFalse((self.root / "disabled").exists())

    def test_reject_traversal_and_extra_fields(self):
        for changed in ({"dropins": {"../x.service": "[Service]\nNice=5"}},
                        {"id": "../escape"}, {"script": "bad"}):
            with self.assertRaises(ext.Error):
                ext.validate(self.module | changed)

    def test_conflict_rejected_before_write(self):
        self.write(True)
        with self.store.lock():
            state = self.store.read()
            other = self.module | {"id": "other"}
            state["other"] = {"enabled": True, "manifest": other}
            with self.assertRaises(ext.Error):
                self.store.write(state)
        self.assertNotIn("other", self.store.read())


if __name__ == "__main__":
    unittest.main()
