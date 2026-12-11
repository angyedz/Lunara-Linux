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

    def test_stage_produces_self_verifying_bundle(self):
        manifest = self.create()
        destination = self.directory / "preview-bundle"
        result = self.command("stage", [str(destination), *SOURCE])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            {path.name for path in destination.iterdir()},
            {IMAGE, "packages.tsv", "SHA256SUMS", "desktop-iso-manifest.json",
             "desktop-iso-manifest.py", "README.txt"},
        )
        self.assertEqual(json.loads((destination / "desktop-iso-manifest.json").read_text()), manifest)
        self.assertEqual((destination / IMAGE).read_bytes(), (self.directory / IMAGE).read_bytes())
        result = subprocess.run(
            [sys.executable, "desktop-iso-manifest.py", "verify", "."],
            cwd=destination, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("not an installer", (destination / "README.txt").read_text())

    def test_stage_rejects_wrong_build(self):
        self.create()
        destination = self.directory / "preview-bundle"
        for index, value in ((1, "other/repo"), (3, "b" * 40), (5, "124"), (7, "3")):
            with self.subTest(field=SOURCE[index - 1]):
                expected = SOURCE.copy()
                expected[index] = value
                result = self.command("stage", [str(destination), *expected])
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("does not match the expected", result.stderr)
                self.assertFalse(destination.exists())

    def test_stage_rejects_corrupted_files_and_leaves_no_bundle(self):
        self.create()
        destination = self.directory / "preview-bundle"
        (self.directory / "packages.tsv").write_text("different list")
        result = self.command("stage", [str(destination), *SOURCE])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("does not match the manifest", result.stderr)
        self.assertFalse(destination.exists())
        self.assertEqual(list(self.directory.glob(".lunara-stage-*")), [])

    def test_stage_does_not_replace_existing_destination(self):
        self.create()
        destination = self.directory / "preview-bundle"
        destination.mkdir()
        (destination / "keep").touch()
        result = self.command("stage", [str(destination), *SOURCE])
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual({item.name for item in destination.iterdir()}, {"keep"})

    def test_stage_rejects_symlink_inputs(self):
        self.create()
        destination = self.directory / "preview-bundle"
        package_list = self.directory / "packages.tsv"
        package_list.rename(self.directory / "actual-list")
        package_list.symlink_to("actual-list")
        result = self.command("stage", [str(destination), *SOURCE])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("must be a regular file", result.stderr)
        self.assertFalse(destination.exists())

    def test_notice_archive_is_bound_to_schema_two_bundle(self):
        filename = "package-notices.tar.gz"
        archive = self.directory / filename
        archive.write_bytes(b"notice archive fixture")
        result = self.command("create", [*SOURCE, "--include-notices"])
        self.assertEqual(result.returncode, 0, result.stderr)
        manifest = json.loads((self.directory / "desktop-iso-manifest.json").read_text())
        self.assertEqual(manifest["schema_version"], 2)
        self.assertEqual(manifest["files"][filename]["sha256"], hashlib.sha256(archive.read_bytes()).hexdigest())
        target = self.directory / "staged"
        result = self.command("stage", [str(target), *SOURCE, "--require-notices"])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((target / filename).read_bytes(), archive.read_bytes())
        archive.write_bytes(b"altered notices")
        result = self.command("verify")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("does not match the manifest", result.stderr)

    def test_required_notices_reject_missing_archive_and_legacy_manifest(self):
        result = self.command("create", [*SOURCE, "--include-notices"])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("package-notices.tar.gz", result.stderr)
        self.create()
        target = self.directory / "staged"
        result = self.command("stage", [str(target), *SOURCE, "--require-notices"])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("requires a package notices inventory", result.stderr)
        self.assertFalse(target.exists())
