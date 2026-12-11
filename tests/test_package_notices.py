import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "build-package-notices.py"
SPEC = importlib.util.spec_from_file_location("build_package_notices", SCRIPT)
NOTICE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(NOTICE)


def status(package, version, *, arch="all", multi_arch="", source="", installed="installed"):
    return (
        f"Package: {package}\n"
        f"Status: {'install ok' if installed == 'installed' else 'deinstall ok'} {installed}\n"
        "Priority: optional\nSection: misc\n"
        f"Architecture: {arch}\n"
        + (f"Multi-Arch: {multi_arch}\n" if multi_arch else "")
        + (f"Source: {source}\n" if source else "")
        + f"Version: {version}\n"
        "Maintainer: Test <test@example.invalid>\nDescription: Test fixture\n\n"
    )


class PackageNoticesTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.rootfs = self.directory / "rootfs"
        self.project = self.directory / "project"
        self.project.mkdir()
        self.output = self.directory / "package-notices.tar.gz"

    def write(self, relative, data):
        path = self.rootfs / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def link(self, relative, target):
        path = self.rootfs / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.symlink_to(target)

    def json_document(self, archive, name):
        return json.load(archive.extractfile(name))

    def test_exact_package_identity_source_shared_docs_and_missing_notice(self):
        self.write("var/lib/dpkg/status", (
            status("sample", "3:1.2-4+b2", arch="amd64", multi_arch="same", source="upstream (3:1.2-4)")
            + status("sample", "3:1.2-4+b2", arch="arm64", multi_arch="same", source="upstream (3:1.2-4)")
            + status("second", "2.0-1")
            + status("unavailable", "1")
            + status("residual", "6", installed="config-files")
        ).encode())
        notice_data = b"exact notice bytes\r\n\xff\n"
        self.write("usr/share/doc/sample/copyright", notice_data)
        self.link("usr/share/doc/second", "/usr/share/doc/sample")
        self.write("usr/share/common-licenses/fixture-license", notice_data)

        self.assertEqual(NOTICE.build_archive(self.rootfs, self.output, self.project), (4, 1, 3))
        with tarfile.open(self.output) as archive:
            document = self.json_document(archive, "package-sources.json")
            rows = {row["package"]: row for row in document["packages"]}
            self.assertEqual(set(rows), {"sample:amd64", "sample:arm64", "second", "unavailable"})
            self.assertEqual(rows["sample:amd64"]["version"], "3:1.2-4+b2")
            self.assertEqual(rows["sample:amd64"]["source"], {
                "name": "upstream", "version": "3:1.2-4",
                "explicit_source_field": "upstream (3:1.2-4)", "status": "reported-by-dpkg",
            })
            self.assertEqual(rows["second"]["source"]["name"], "second")
            self.assertIsNone(rows["second"]["source"]["explicit_source_field"])
            self.assertEqual(rows["second"]["copyright"]["notice"]["resolved_path"],
                             "/usr/share/doc/sample/copyright")
            self.assertEqual(rows["second"]["copyright"]["notice"]["archive_path"],
                             rows["sample:arm64"]["copyright"]["notice"]["archive_path"])
            self.assertEqual(rows["unavailable"]["copyright"]["attempts"][0]["status"], "missing")
            self.assertEqual(document["common_licenses"]["entries"][0]["status"], "included")
            entries = [name for name in archive.getnames() if name.startswith("notice-text/")]
            self.assertEqual(len(entries), 1)
            self.assertEqual(archive.extractfile(entries[0]).read(), notice_data)
            self.assertEqual(self.json_document(archive, "lunara-project-notices.json")[
                "components_without_located_notice"], 3)

    def test_links_cannot_escape_root_and_fifo_is_not_opened(self):
        external = self.directory / "outside-notice"
        external.write_bytes(b"do not copy this external file")
        self.write("var/lib/dpkg/status", "".join(status(package, "1") for package in
                   ("absolute", "relative", "looping", "pipe")).encode())
        self.link("usr/share/doc/absolute/copyright", str(external))
        self.link("usr/share/doc/relative/copyright", "../../../../../outside-notice")
        self.link("usr/share/doc/looping/copyright", "copyright")
        fifo = self.rootfs / "usr/share/doc/pipe/copyright"
        fifo.parent.mkdir(parents=True)
        NOTICE.os.mkfifo(fifo)

        self.assertEqual(NOTICE.build_archive(self.rootfs, self.output, self.project), (4, 4, 3))
        with tarfile.open(self.output) as archive:
            document = self.json_document(archive, "package-sources.json")
            actual = {row["package"]: row["copyright"]["attempts"][0]["status"]
                      for row in document["packages"]}
            self.assertEqual(actual, {"absolute": "missing", "relative": "unsafe-or-unsupported",
                                      "looping": "unsafe-or-unsupported", "pipe": "unsafe-or-unsupported"})
            self.assertFalse(any(name.startswith("notice-text/") for name in archive.getnames()))

    def test_project_notices_are_separate_and_archive_is_reproducible(self):
        self.write("var/lib/dpkg/status", status("lunara-lpkg", "0.6.1-1").encode())
        (self.project / "branding").mkdir()
        (self.project / "branding" / "COPYING.txt").write_bytes(b"asset notice fixture\n")
        NOTICE.build_archive(self.rootfs, self.output, self.project)
        first = self.output.read_bytes()
        NOTICE.build_archive(self.rootfs, self.output, self.project)
        self.assertEqual(first, self.output.read_bytes())
        with tarfile.open(self.output) as archive:
            document = self.json_document(archive, "package-sources.json")
            self.assertEqual(document["packages"][0]["project_component"], "lunara-code-and-configuration")
            project = self.json_document(archive, "lunara-project-notices.json")
            self.assertEqual(project["components_without_located_notice"], 2)
            branding = next(group for group in project["components"]
                            if group["component"] == "lunara-branding-and-assets")
            entry = branding["files"][0]["archive_path"]
            self.assertEqual(entry, "lunara-notice-text/branding/COPYING.txt")
            self.assertEqual(archive.extractfile(entry).read(), b"asset notice fixture\n")

    def test_cli_prints_counts_from_target_and_rejects_missing_status(self):
        command = [sys.executable, str(SCRIPT), str(self.rootfs), str(self.output)]
        self.rootfs.mkdir()
        missing = subprocess.run(command, capture_output=True, text=True)
        self.assertNotEqual(missing.returncode, 0)
        self.assertFalse(self.output.exists())

        self.write("var/lib/dpkg/status", status("synthetic", "1.2-1").encode())
        result = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Installed packages: 1", result.stdout)
        self.assertIn("Missing package notices: 1", result.stdout)

    def test_cli_requires_exact_sorted_installed_only_package_list_when_given(self):
        self.write("var/lib/dpkg/status", (
            status("zebra", "1.0-1") + status("aardvark", "3.2-2")
            + status("residual", "6", installed="config-files")
        ).encode())
        table = self.directory / "packages.tsv"
        command = [sys.executable, str(SCRIPT), str(self.rootfs), str(self.output),
                   "--package-list", str(table)]
        for not_exact in (b"aardvark\t3.2-1\nzebra\t1.0-1\n",
                          b"zebra\t1.0-1\naardvark\t3.2-2\n",
                          b"aardvark\t3.2-2\nresidual\t6\nzebra\t1.0-1\n"):
            table.write_bytes(not_exact)
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("does not match packages.tsv", result.stderr)
            self.assertFalse(self.output.exists())
        table.write_bytes(b"aardvark\t3.2-2\nzebra\t1.0-1\n")
        result = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.output.is_file())
