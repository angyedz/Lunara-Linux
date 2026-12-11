import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "desktop-iso-manifest.py"
IMAGE = "lunara-amd64.iso"
SHA256 = hashlib.sha256(b"desktop ISO fixture").hexdigest()
SOURCE = ["--repository", "angyedz/Lunara-Linux", "--commit", "a" * 40,
          "--run-id", "123", "--run-attempt", "2"]


class DesktopIsoManifestTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        (self.directory / IMAGE).write_bytes(b"desktop ISO fixture")
        (self.directory / "SHA256SUMS").write_text(f"{SHA256}  {IMAGE}\n")
        (self.directory / "packages.tsv").write_text("lunara-lpkg\t0.6.0-1\n")

    def command(self, action, options=()):
        return subprocess.run(
            [sys.executable, str(SCRIPT), action, str(self.directory), *options],
            capture_output=True, text=True,
        )

    def create(self):
        result = self.command("create", SOURCE)
        self.assertEqual(result.returncode, 0, result.stderr)
        path = self.directory / "desktop-iso-manifest.json"
        return json.loads(path.read_text())

    def test_create_and_verify_desktop_build(self):
        manifest = self.create()
        self.assertEqual(manifest["architecture"], "amd64")
        self.assertEqual(manifest["source"]["commit"], "a" * 40)
        self.assertEqual(manifest["github_actions"], {"run_id": 123, "run_attempt": 2})
        self.assertEqual(manifest["files"][IMAGE], {
            "size_bytes": len(b"desktop ISO fixture"), "sha256": SHA256,
        })
        result = self.command("verify")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(SHA256, result.stdout)

    def test_create_rejects_bad_checksum(self):
        (self.directory / "SHA256SUMS").write_text(f"{'0' * 64}  {IMAGE}\n")
        result = self.command("create", SOURCE)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("SHA256SUMS does not match the ISO", result.stderr)
        self.assertFalse((self.directory / "desktop-iso-manifest.json").exists())

    def test_verify_rejects_altered_package_manifest(self):
        self.create()
        (self.directory / "packages.tsv").write_text("lunara-lpkg\t0.6.0-2\n")
        result = self.command("verify")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("does not match the manifest", result.stderr)

    def test_verify_rejects_altered_iso_with_updated_checksum(self):
        self.create()
        altered = b"different fixture"
        (self.directory / IMAGE).write_bytes(altered)
        (self.directory / "SHA256SUMS").write_text(
            f"{hashlib.sha256(altered).hexdigest()}  {IMAGE}\n"
        )
        result = self.command("verify")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("does not match the manifest", result.stderr)
