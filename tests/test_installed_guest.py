"""Host-side fixture tests for the disposable installed-guest acceptance probe."""

import copy
import importlib.util
import io
from pathlib import Path
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "installer/installed-test/check.py"
SPEC = importlib.util.spec_from_file_location("installed_check", SCRIPT)
CHECK = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CHECK)

ROOT = {"source": "/dev/vda2", "target": "/", "fstype": "ext4"}
ESP = {"source": "/dev/vda1", "target": "/boot/efi", "fstype": "vfat"}
DISK = {"path": "/dev/vda", "type": "disk", "serial": CHECK.SERIAL,
        "size": CHECK.SIZE, "ro": False, "pttype": "gpt", "children": [
            {"path": "/dev/vda1", "type": "part", "pkname": "vda", "ro": False,
             "parttype": CHECK.ESP_TYPE},
            {"path": "/dev/vda2", "type": "part", "pkname": "vda", "ro": False,
             "parttype": "0fc63daf-8483-4772-8e79-3d69d8477de4"},
        ]}
SESSION = {"Name": CHECK.USER, "User": "1000", "Service": "sddm", "Seat": "seat0",
           "Remote": "no", "Active": "yes", "Class": "user", "Type": "x11", "Display": ":0"}


class InstalledGuestTests(unittest.TestCase):
    def test_exact_installed_mounts(self):
        CHECK.validate_storage({"blockdevices": [DISK]}, ROOT, ESP)
        for root, esp in ((ROOT | {"fstype": "overlay"}, ESP),
                          (ROOT, ESP | {"source": "/dev/sda1"}),
                          (ROOT, ESP | {"target": "/"}),
                          (ROOT | {"source": "/dev/vda1"}, ESP)):
            with self.subTest(root=root, esp=esp), self.assertRaises(CHECK.Refused):
                CHECK.validate_storage({"blockdevices": [DISK]}, root, esp)

    def test_refuses_live_optical_and_unexpected_disk_or_partition(self):
        invalid = [
            [DISK, {"path": "/dev/sr0", "type": "rom"}],
            [DISK, {"path": "/dev/sda", "type": "disk"}],
            [DISK | {"serial": "another-disk"}],
            [DISK | {"size": 1}],
            [DISK | {"pttype": "dos"}],
        ]
        wrong_esp = copy.deepcopy(DISK)
        wrong_esp["children"][0]["parttype"] = wrong_esp["children"][1]["parttype"]
        invalid.append([wrong_esp])
        nested = copy.deepcopy(DISK)
        nested["children"][1]["children"] = [{"type": "crypt"}]
        invalid.append([nested])
        for devices in invalid:
            with self.subTest(devices=devices), self.assertRaises(CHECK.Refused):
                CHECK.validate_storage({"blockdevices": devices}, ROOT, ESP)

    def test_config_ignores_disabled_autologin_but_rejects_an_enabled_fragment(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            regular = folder / "test.conf"
            regular.write_text("[General]\nDisplayServer=x11\n[Autologin]\nUser=\n")
            CHECK.validate_sddm([folder / "missing", regular])
            linked = folder / "linked.conf"
            linked.symlink_to(regular)
            with self.assertRaisesRegex(CHECK.Refused, "unsafe"):
                CHECK.validate_sddm([linked])
            alternate = folder / "test2.conf"
            alternate.write_text("[Autologin]\nUser=lunara\n")
            with self.assertRaisesRegex(CHECK.Refused, "autologin"):
                CHECK.validate_sddm([alternate, regular])

    def test_requires_an_ordinary_active_local_x11_session(self):
        self.assertTrue(CHECK.validate_session(SESSION, 1000))
        for field, value in (("Service", "sddm-autologin"), ("Service", "sddm-greeter"),
                             ("Remote", "yes"), ("Active", "no"), ("Class", "greeter"),
                             ("Type", "wayland"), ("Seat", ""), ("User", "0"),
                             ("Display", "remote:0"), ("Name", "lunara")):
            with self.subTest(field=field):
                self.assertFalse(CHECK.validate_session(SESSION | {field: value}, 1000))

    def test_reports_success_only_after_login_and_mapped_panel(self):
        argv = ["--disposable-installed-test"]
        with patch.object(CHECK, "acceptance") as acceptance:
            for outcome, marker, expected in ((None, "LUNARA_INSTALLED_BOOT_OK", 0),
                                               (CHECK.Refused("no GUI"), "LUNARA_INSTALLED_BOOT_FAILED", 2)):
                with self.subTest(outcome=outcome), redirect_stdout(io.StringIO()) as out, \
                        redirect_stderr(io.StringIO()) as err:
                    acceptance.side_effect = outcome
                    self.assertEqual(CHECK.main(argv), expected)
                    self.assertIn(marker, out.getvalue() + err.getvalue())
                    if outcome:
                        self.assertNotIn("LUNARA_INSTALLED_BOOT_OK", out.getvalue())
        with patch.object(CHECK, "session_display", return_value=":0") as display, \
                patch.object(CHECK, "verify_panel") as verify:
            CHECK.wait_for_login(1000)
            display.assert_called_once_with(1000)
            verify.assert_called_once_with(1000, ":0")

    def test_mapped_panel_cannot_be_replaced_with_session_only(self):
        with patch.object(CHECK, "session_display", return_value=":0"), \
                patch.object(CHECK, "verify_panel", side_effect=CHECK.Waiting("no dock")), \
                patch.object(CHECK.time, "sleep"), \
                patch.object(CHECK.time, "monotonic", side_effect=[0, 0, 1, 2]):
            with self.assertRaisesRegex(CHECK.Refused, "timed out.*no dock"):
                CHECK.wait_for_login(1000, timeout=2)
