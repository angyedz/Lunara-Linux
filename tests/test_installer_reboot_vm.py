"""Validate the development-only two-boot host protocol without a real installer."""

import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().with_name("installer-reboot-vm.py")
SPEC = importlib.util.spec_from_file_location("installer_reboot_vm", SCRIPT)
VM = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(VM)


FAKE_QEMU = """
import json
import os
from pathlib import Path
import sys

args = sys.argv[1:]
nodes = {node['node-name']: node for index, flag in enumerate(args) if flag == '-blockdev'
         for node in [json.loads(args[index + 1])]}
disk = Path(nodes['installfixture']['file']['filename'])
variables = Path([args[i + 1].split('file=', 1)[1] for i, flag in enumerate(args)
                  if flag == '-drive'][-1])
if '-add-fd' in args:
    assert set(nodes) == {'installfixture', 'livemedia'}
    assert nodes['livemedia']['read-only'] and nodes['livemedia']['file']['read-only']
    read_fd = int(args[args.index('-add-fd') + 1].split(',')[0].split('=')[1])
    assert os.read(read_fd, 3) == b'iso'
    with disk.open('rb') as handle:
        assert handle.read(1) == bytes([0])
    assert variables.read_text() == 'vars template'
    variables.write_text('mutated UEFI settings')
    print('Lunara installer ', end='', flush=True)
    print('write test', flush=True)
    assert sys.stdin.read(1) == 'i'
    scenario = os.environ.get('LUNARA_FAKE_INSTALL', 'success')
    if scenario == 'refused':
        print('LUNARA_INSTALL_TEST_REFUSED')
    else:
        if scenario != 'blank':
            with disk.open('r+b') as handle:
                handle.write(b'test disk writes only')
        print('LUNARA_INSTALL_TEST_WRITTEN')
else:
    assert set(nodes) == {'installfixture'}
    assert variables.read_text() == 'mutated UEFI settings'
    with disk.open('rb') as handle:
        assert handle.read(4) == b'test'
    if os.environ.get('LUNARA_FAKE_INSTALL') == 'installed-failed':
        print('LUNARA_INSTALLED_BOOT_FAILED')
    else:
        print('LUNARA_INSTALLED_BOOT_OK')
"""

FAKE_COMPARE = """
from pathlib import Path
import sys

disk, blank = map(Path, sys.argv[-2:])
with disk.open('rb') as data, blank.open('rb') as reference:
    sys.exit(0 if data.read(512) == reference.read(512) else 1)
"""


class InstallerRebootHarnessTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)

    def test_only_first_boot_has_readonly_media_and_only_new_disk_is_attached(self):
        disk = Path("/fixture/install.raw")
        variables = Path("/fixture/vars.fd")
        first = VM.vm_command(disk, variables, iso_fd=7)
        second = VM.vm_command(disk, variables)

        def nodes(args):
            return [json.loads(args[i + 1]) for i, flag in enumerate(args) if flag == "-blockdev"]

        self.assertEqual(len(nodes(first)), 2)
        self.assertEqual(nodes(first)[1]["file"]["filename"], "/dev/fdset/1")
        self.assertTrue(nodes(first)[1]["read-only"])
        self.assertTrue(nodes(first)[1]["file"]["read-only"])
        self.assertEqual(nodes(second), nodes(first)[:1])
        self.assertEqual(nodes(second)[0]["file"]["filename"], str(disk))
        self.assertEqual(first[first.index("-add-fd") + 1], "fd=7,set=1")
        for args in (first, second):
            self.assertEqual(args[args.index("-nic") + 1], "none")
            self.assertEqual(args[args.index("-accel") + 1], "tcg")
            self.assertIn("type=1,product=Lunara CI Install Test", args)
            self.assertEqual(
                [args[i + 1] for i, flag in enumerate(args) if flag == "-drive"],
                [f"if=pflash,format=raw,readonly=on,file={VM.CODE}",
                 f"if=pflash,format=raw,file={variables}"],
            )
            for flag in ("-virtfs", "-fsdev", "-netdev", "-usb"):
                self.assertNotIn(flag, args)
            self.assertFalse(any(arg.startswith(("vfio-", "usb-host")) for arg in args))
            self.assertTrue(any("serial=lunara-install-ci" in arg for arg in args))
        self.assertNotIn("-add-fd", second)
        self.assertFalse(any("ide-cd" in arg for arg in second))

    def test_markers_are_phase_specific_and_refusals_override_success(self):
        VM.require_marker(VM.LIVE_OK + "\n", live=True)
        VM.require_marker(VM.INSTALLED_OK + "\n", live=False)
        for live, marker in ((True, VM.LIVE_OK), (False, VM.INSTALLED_OK)):
            opposite = VM.INSTALLED_OK if live else VM.LIVE_OK
            for serial in ("not ready", "quoted " + marker, opposite, f"{marker}\n{opposite}",
                           f"{marker}\n{marker}", f"{marker}\n{VM.REFUSALS[0]}"):
                with self.subTest(live=live, serial=serial), self.assertRaises(RuntimeError):
                    VM.require_marker(serial, live=live)

    def test_iso_input_rejects_empty_file_symlink_and_device(self):
        empty = self.directory / "empty.iso"
        empty.touch()
        plain = self.directory / "plain.iso"
        plain.write_bytes(b"fixture")
        link = self.directory / "link.iso"
        link.symlink_to(plain)
        for path in (empty, link, Path("/dev/null"), self.directory):
            with self.subTest(path=path), self.assertRaises(ValueError):
                with VM.open_iso_readonly(path):
                    self.fail("unsupported ISO path accepted")
        with VM.open_iso_readonly(plain) as fd:
            self.assertEqual(os.read(fd, 7), b"fixture")
            with self.assertRaises(OSError):
                os.write(fd, b"not allowed")
        self.assertEqual(plain.read_bytes(), b"fixture")

    def test_disk_compare_errors_are_not_accepted_as_writes(self):
        disk, reference = (self.directory / name for name in ("disk.raw", "blank.raw"))
        for path in (disk, reference):
            VM.create_sparse_disk(path)
        with self.assertRaises(FileExistsError):
            VM.create_sparse_disk(disk)
        for code in (0, 1, 2, 3, 4):
            with self.subTest(code=code), patch.object(VM.subprocess, "run") as run:
                run.return_value.returncode = code
                if code == 1:
                    VM.check_written_disk(disk, reference)
                else:
                    with self.assertRaises(RuntimeError):
                        VM.check_written_disk(disk, reference)

    def fake_path(self):
        for name, program in (("qemu-system-x86_64", FAKE_QEMU), ("qemu-img", FAKE_COMPARE)):
            path = self.directory / name
            path.write_text(f"#!{sys.executable}\n{program}", encoding="utf-8")
            path.chmod(0o755)
        return str(self.directory) + os.pathsep + os.environ.get("PATH", "")

    def test_cli_executes_two_boots_but_never_reboots_after_blank_disk_or_refusal(self):
        path = self.fake_path()
        iso = self.directory / "input.iso"
        iso.write_bytes(b"iso fixture bytes")
        variables = self.directory / "vars-template.fd"
        variables.write_text("vars template")
        for scenario in ("success", "blank", "refused", "installed-failed"):
            with self.subTest(scenario=scenario):
                output = self.directory / scenario
                with patch.dict(os.environ, {"PATH": path, "LUNARA_FAKE_INSTALL": scenario}), \
                        patch.object(VM, "VARS", variables), patch.object(VM.os, "geteuid", return_value=1000), \
                        patch.object(sys, "argv", [str(SCRIPT), str(iso), str(output)]):
                    if scenario == "success":
                        VM.main()
                    else:
                        with self.assertRaises(SystemExit) as error, patch("sys.stderr"):
                            VM.main()
                        self.assertEqual(error.exception.code, 1)
                self.assertEqual(variables.read_text(), "vars template")
                self.assertEqual(iso.read_bytes(), b"iso fixture bytes")
                self.assertTrue((output / "installer-live-serial.log").is_file())
                if scenario == "success":
                    report = json.loads((output / VM.REPORT).read_text())
                    self.assertIs(report["installed_boot_has_iso"], False)
                    self.assertTrue((output / "installer-installed-serial.log").is_file())
                else:
                    self.assertFalse((output / VM.REPORT).exists())
                    self.assertEqual((output / "installer-installed-serial.log").exists(),
                                     scenario == "installed-failed")

    def test_ordinary_boot_with_marker_but_no_explicit_test_menu_fails(self):
        cmd = [sys.executable, "-c", f"print({VM.LIVE_OK!r})"]
        with self.assertRaisesRegex(RuntimeError, "GRUB entry never appeared"):
            VM.boot(cmd, self.directory / "ordinary.log", live=True, timeout=5)

    def test_boot_timeout_stops_stalled_process(self):
        cmd = [sys.executable, "-c", "import time; time.sleep(60)"]
        with self.assertRaisesRegex(RuntimeError, "timed out"):
            VM.boot(cmd, self.directory / "stalled.log", live=False, timeout=0.1)

    def test_serial_log_is_bounded_even_when_guest_spams(self):
        cmd = [sys.executable, "-c", "print('x' * 8192)"]
        log = self.directory / "spam.log"
        with patch.object(VM, "SERIAL_LIMIT", 1024):
            with self.assertRaisesRegex(RuntimeError, "exceeded size limit"):
                VM.boot(cmd, log, live=False, timeout=5)
        self.assertLessEqual(log.stat().st_size, 1024)
