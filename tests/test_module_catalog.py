"""Public lpkg catalog command and adversarial local input checks."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lpkg"))
import module_catalog
import runtime

FIXTURE = ROOT / "tests/fixtures/module-catalog/projects.json"


class ModuleCatalogTests(unittest.TestCase):
    def lpkg(self, *args, check=True):
        return subprocess.run([sys.executable, str(ROOT / "lpkg/lpkg.py"), "module", "catalog", *args],
                              capture_output=True, text=True, timeout=5, check=check)

    def test_bundled_first_party_example_discovered_through_lpkg(self):
        report = json.loads(self.lpkg("runtime-demo", "--json").stdout)
        self.assertEqual(report["catalog_origin"], "bundled")
        self.assertIs(report["discovery_only"], True)
        row, = report["projects"]
        self.assertEqual(row["channel"], "official")
        self.assertEqual(row["github_url"], "https://github.com/angyedz/Lunara-Linux")
        self.assertTrue((ROOT / row["path"] / "module.json").is_file())
        self.assertEqual(json.loads(self.lpkg("--channel", "community", "--json").stdout)["projects"], [])

    def test_separate_fixture_channel_query_and_missing_id(self):
        report = json.loads(self.lpkg("--file", str(FIXTURE), "--channel", "community", "--json").stdout)
        self.assertEqual(report["catalog_origin"], "local-file")
        row, = report["projects"]
        self.assertEqual(row["id"], "community-fixture")
        self.assertEqual(row["channel"], "community")
        human = self.lpkg("official-fixture", "--file", str(FIXTURE)).stdout
        self.assertIn("self-declared, not verified endorsements", human)
        self.assertIn("source: examples/test", human)
        missing = self.lpkg("not-there", "--file", str(FIXTURE), check=False)
        self.assertEqual(missing.returncode, 1)
        self.assertIn("project not found", missing.stderr)

    def test_discovery_does_not_initialize_runtime_store(self):
        with patch.object(runtime, "Store", side_effect=AssertionError("runtime store was initialized")), patch.object(
            sys, "argv", ["lpkg module", "catalog", "--file", str(FIXTURE)]
        ), patch("builtins.print"):
            runtime.main()

    def test_invalid_repo_duplicate_id_and_control_labels_fail_closed(self):
        source = json.loads(FIXTURE.read_text())
        first = source["projects"][0]
        for fields in ({"repository": "https://github.com/owner/repo"},
                       {"repository": "github.com@example.org/a"},
                       {"repository": "owner/.."},
                       {"path": "foo/../bar"},
                       {"title": "\x1b[31mred"},
                       {"summary": "bad\u202edirection"},
                       {"channel": "trusted"}):
            with self.subTest(fields=fields), tempfile.TemporaryDirectory() as work:
                path = Path(work) / "catalog.json"
                path.write_text(json.dumps({"schema": 1, "projects": [first | fields]}))
                result = self.lpkg("--file", str(path), check=False)
                self.assertEqual(result.returncode, 1)
                self.assertIn("module catalog: project 1:", result.stderr)
                self.assertEqual(result.stdout, "")
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "catalog.json"
            path.write_text(json.dumps({"schema": 1, "projects": [first, first]}))
            self.assertIn("invalid or repeated ID", self.lpkg("--file", str(path), check=False).stderr)

    def test_malformed_and_oversized_json_is_bounded(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "catalog.json"
            for data, error in ((b'{"schema":1,"schema":1,"projects":[]}', "duplicate JSON key"),
                                (b'{"schema":NaN,"projects":[]}', "nonstandard JSON constant"),
                                (b"\xff", "malformed UTF-8 JSON"),
                                (b"[" * 2000, "malformed UTF-8 JSON"),
                                (b" " * (module_catalog.MAX_BYTES + 1), "exceeds 64 KiB")):
                with self.subTest(error=error):
                    path.write_bytes(data)
                    result = self.lpkg("--file", str(path), check=False)
                    self.assertEqual(result.returncode, 1)
                    self.assertIn(error, result.stderr)
                    self.assertEqual(result.stdout, "")

    def test_local_fifo_and_symlink_are_refused_without_waiting(self):
        with tempfile.TemporaryDirectory() as work:
            link, pipe = Path(work) / "catalog-link", Path(work) / "catalog-fifo"
            link.symlink_to(FIXTURE)
            os.mkfifo(pipe)
            for path in (link, pipe):
                result = self.lpkg("--file", str(path), check=False)
                self.assertEqual(result.returncode, 1)
                self.assertIn("expected a regular, non-symlink file", result.stderr)


if __name__ == "__main__":
    unittest.main()
