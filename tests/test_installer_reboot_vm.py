"""Validate the development-only two-boot host protocol without a real installer."""

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch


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
    scenario = os.environ.get('LUNARA_FAKE_INSTALL', 'success')
    if scenario == 'installed-failed':
        print('LUNARA_INSTALLED_BOOT_FAILED')
    elif scenario == 'premature-success':
        print('LUNARA_INSTALLED_BOOT_OK')
    else:
        import time
        endpoint = args[args.index('-qmp') + 1]
        assert endpoint.startswith('unix:')
        qmp = Path(endpoint.removeprefix('unix:').split(',')[0])
        sent = qmp.with_suffix('.sent')
        print('LUNARA_INSTALLED_', end='', flush=True)
        print('GREETER_READY', flush=True)
        limit = time.monotonic() + 5
        while not sent.exists() and time.monotonic() < limit:
            time.sleep(.025)
        assert sent.read_text() == 'login sent'
        if scenario == 'duplicate-ready':
            print('LUNARA_INSTALLED_GREETER_READY')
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
        qmp = Path("/fixture/greeter.sock")
        second = VM.vm_command(disk, variables, greeter_qmp=qmp)
        with self.assertRaisesRegex(ValueError, "must not have"):
            VM.vm_command(disk, variables, iso_fd=7, greeter_qmp=qmp)
        self.assertNotIn("-qmp", first)
        self.assertEqual(second[second.index("-qmp") + 1], "unix:/fixture/greeter.sock,server=on,wait=off")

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

    def test_damaged_iso_never_creates_disk_or_calls_qemu(self):
        iso = self.directory / "fixture.iso"
        iso.write_bytes(b"iso damaged")
        output = self.directory / "output"
        with patch.object(VM.os, "geteuid", return_value=1000), \
                patch.object(VM, "create_sparse_disk") as disk, patch.object(VM, "boot") as boot:
            with self.assertRaisesRegex(RuntimeError, "SHA-256 mismatch before QEMU"):
                VM.run(iso, output, hashlib.sha256(b"iso original").hexdigest())
            disk.assert_not_called()
            boot.assert_not_called()
        self.assertFalse(output.exists())

    def test_media_verification_hashes_the_same_fd_without_consuming_it(self):
        iso = self.directory / "fixture.iso"
        payload = b"iso" * (1024**2)
        iso.write_bytes(payload)
        sha256 = hashlib.sha256(payload).hexdigest()
        with VM.open_iso_readonly(iso) as fd:
            iso.rename(self.directory / "original.iso")
            iso.write_bytes(b"other file")
            self.assertEqual(VM.verify_iso(fd, sha256.upper()), (sha256, len(payload)))
            self.assertEqual(os.read(fd, 3), b"iso")
            with self.assertRaisesRegex(ValueError, "64 hex digits"):
                VM.verify_iso(fd, "bad reference")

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
        sha256 = hashlib.sha256(iso.read_bytes()).hexdigest()
        variables = self.directory / "vars-template.fd"
        variables.write_text("vars template")
        def signal_login(endpoint, _deadline):
            endpoint.with_suffix(".sent").write_text("login sent")

        for scenario in ("success", "blank", "refused", "installed-failed", "premature-success", "duplicate-ready"):
            with self.subTest(scenario=scenario):
                output = self.directory / scenario
                with patch.dict(os.environ, {"PATH": path, "LUNARA_FAKE_INSTALL": scenario}), \
                        patch.object(VM, "VARS", variables), patch.object(VM.os, "geteuid", return_value=1000), \
                        patch.object(VM, "submit_fixture_login", side_effect=signal_login) as submit, \
                        patch.object(sys, "argv", [str(SCRIPT), str(iso), str(output), "--expected-sha256", sha256]):
                    if scenario == "success":
                        VM.main()
                    else:
                        with self.assertRaises(SystemExit) as error, patch("sys.stderr"):
                            VM.main()
                        self.assertEqual(error.exception.code, 1)
                self.assertEqual(submit.call_count, int(scenario in ("success", "duplicate-ready")))
                self.assertEqual(variables.read_text(), "vars template")
                self.assertEqual(iso.read_bytes(), b"iso fixture bytes")
                self.assertTrue((output / "installer-live-serial.log").is_file())
                stages = [json.loads(row) for row in (output / VM.STAGES).read_text().splitlines()]
                self.assertEqual(stages[0], {"schema": 1, "stage": "iso-digest-verified",
                                              "iso_sha256": sha256, "iso_size_bytes": iso.stat().st_size})
                expected = ["iso-digest-verified"]
                if scenario not in ("blank", "refused"):
                    expected += ["live-write-verified", "disk-only-boot-requested"]
                    self.assertTrue(stages[1]["disk_changed"])
                    self.assertFalse(stages[2]["iso_attached"])
                    self.assertEqual(stages[2]["firmware_variables"], "reused-from-install")
                if scenario == "success":
                    expected.append("installed-login-verified")
                    self.assertFalse(stages[3]["bootloader_identity_verified"])
                self.assertEqual([row["stage"] for row in stages], expected)
                if scenario == "success":
                    report = json.loads((output / VM.REPORT).read_text())
                    self.assertEqual(report["schema"], 2)
                    self.assertEqual(report["iso_sha256"], sha256)
                    self.assertEqual(report["iso_size_bytes"], iso.stat().st_size)
                    self.assertIs(report["installed_boot_has_iso"], False)
                    self.assertEqual(report["installed_greeter_marker"], VM.GREETER_READY)
                    self.assertEqual(report["installed_login_input"], "fixture-password-over-private-qmp")
                    self.assertTrue((output / "installer-installed-serial.log").is_file())
                else:
                    self.assertFalse((output / VM.REPORT).exists())
                    self.assertEqual((output / "installer-installed-serial.log").exists(),
                                     scenario in ("installed-failed", "premature-success", "duplicate-ready"))

    def test_qmp_uses_only_fixture_keys_and_no_shell_or_control_commands(self):
        channel = MagicMock()
        channel.__enter__.return_value = channel
        responses = [{"QMP": {}}, {"event": "RESUME"}, {"id": 1, "return": {}},
                     {"id": 2, "return": {"running": True}}]
        responses.extend({"id": i, "return": {}}
                         for i in range(3, 4 + len(VM.FIXTURE_PASSWORD)))
        fragments = json.dumps(responses[0]).encode("ascii") + b"\n"
        channel.recv.side_effect = [fragments[:5], fragments[5:]] + [
            json.dumps(reply).encode("ascii") + b"\n" for reply in responses[1:]]
        qmp = self.directory / "mock.sock"
        with patch.object(VM.socket, "socket", return_value=channel), patch.object(VM.time, "sleep"):
            VM.submit_fixture_login(qmp, VM.time.monotonic() + 5)
        channel.connect.assert_called_once_with(str(qmp))
        calls = [json.loads(args.args[0]) for args in channel.sendall.call_args_list]
        self.assertEqual([item["execute"] for item in calls], [
            "qmp_capabilities", "query-status", *(["send-key"] * (len(VM.FIXTURE_PASSWORD) + 1)),
        ])
        self.assertEqual([item["arguments"]["keys"][0]["data"] for item in calls[2:]],
                         [*VM.FIXTURE_PASSWORD, "ret"])

    def test_qmp_refuses_to_type_at_wrong_greeting_or_stopped_guest(self):
        replies = (
            ([{"not-qmp": {}}], "missing greeter"),
            ([{"QMP": {}}, {"id": 9, "return": {}}], "mismatched qmp_capabilities"),
            ([{"QMP": {}}, {"id": 1, "return": {}}, {"id": 2, "return": {"running": False}}],
             "stopped greeter"),
        )
        for messages, regex in replies:
            channel = MagicMock()
            channel.__enter__.return_value = channel
            channel.recv.side_effect = [
                json.dumps(reply).encode("ascii") + b"\r\n" for reply in messages]
            with self.subTest(regex=regex), patch.object(VM.socket, "socket", return_value=channel), \
                    self.assertRaisesRegex(RuntimeError, regex):
                VM.submit_fixture_login(self.directory / "mock.sock", VM.time.monotonic() + 5)
            self.assertNotIn("send-key", [json.loads(args.args[0])["execute"]
                                          for args in channel.sendall.call_args_list])

    def test_qmp_deadline_and_frame_size_bound_unterminated_data(self):
        channel = MagicMock()
        with self.assertRaisesRegex(TimeoutError, "timed out driving"):
            VM.QMP(channel, VM.time.monotonic() - 0.1).read()
        channel.recv.assert_not_called()
        channel.recv.return_value = b"x" * 4096
        with self.assertRaisesRegex(RuntimeError, "exceeded size limit"):
            VM.QMP(channel, VM.time.monotonic() + 5).read()
        self.assertEqual(channel.recv.call_count, VM.QMP_FRAME_LIMIT // 4096 + 1)

    def test_only_exact_marker_can_submit_and_failure_wins_before_input(self):
        qmp = self.directory / "mock.sock"
        deadline = VM.time.monotonic() + 5
        line = VM.GREETER_READY.encode("ascii")
        with patch.object(VM, "submit_fixture_login") as submit:
            matcher = VM.GreeterHandshake(qmp, deadline)
            matcher.feed(b"quoted " + line + b"\n")
            matcher.feed(line[:12])
            submit.assert_not_called()
            matcher.feed(line[12:] + b"\r\n")
            submit.assert_called_once_with(qmp, deadline)
            with self.assertRaisesRegex(RuntimeError, "duplicate"):
                matcher.feed(line + b"\n")
            matcher = VM.GreeterHandshake(qmp, deadline)
            with self.assertRaisesRegex(RuntimeError, "refusal or failure"):
                matcher.feed(line + b"\n" + VM.REFUSALS[-1].encode("ascii") + b": rejected\n")
            self.assertEqual(submit.call_count, 1)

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
