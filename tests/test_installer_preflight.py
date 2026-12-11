from contextlib import ExitStack
import importlib.util
import json
from pathlib import Path
import stat
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

PATH = Path(__file__).resolve().parents[1] / "scripts/lunara-installer-preflight.py"
spec = importlib.util.spec_from_file_location("preflight", PATH)
preflight = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preflight)


def disk(**changes):
    return dict(name="vda", type="disk", path="/dev/vda", size=16 * 1024**3,
                ro=False, rm=False, fstype=None, pttype=None, mountpoints=[None]) | changes


class InstallerPreflightTest(unittest.TestCase):
    def test_requires_explicit_opt_in_before_inspection(self):
        result = subprocess.run([sys.executable, str(PATH)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn("--disposable-vm", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_unmarked_host_never_calls_disk_tools(self):
        with patch.object(preflight, "read", return_value="unmarked host"), \
                patch.object(preflight.subprocess, "check_output") as run:
            with self.assertRaisesRegex(preflight.Refused, "product marker"):
                preflight.preflight()
            run.assert_not_called()

    def test_mounted_partitioned_wrong_or_too_small_disks_are_rejected(self):
        for bad in (disk(path="/dev/sda"), disk(size=1), disk(ro=True), disk(rm=True),
                    disk(mountpoints=["/"]), disk(mountpoints=None),
                    disk(children=[{"type": "part"}]), disk(fstype="ext4"), disk(pttype="gpt")):
            with self.subTest(disk=bad), self.assertRaises(preflight.Refused):
                preflight.inspect_disk({"blockdevices": [bad]}, preflight.SERIAL)
        for inventory, token in (
            ({"blockdevices": [disk(), disk(path="/dev/sdb")]}, preflight.SERIAL),
            ({"blockdevices": [disk()]}, "different-disk"),
        ):
            with self.assertRaises(preflight.Refused):
                preflight.inspect_disk(inventory, token)

    def test_ambiguous_inventory_remains_denied_and_identifies_devices(self):
        for devices, observed in (
            ([{"name": "loop0", "type": "loop"}], "loop0"),
            ([disk(), disk(name="sda", path="/dev/sda")], "/dev/sda"),
        ):
            with self.subTest(devices=devices):
                with self.assertRaisesRegex(preflight.Refused, "exactly one whole disk") as err:
                    preflight.inspect_disk({"blockdevices": devices}, preflight.SERIAL)
                self.assertIn(observed, str(err.exception))

    def test_preflight_report_and_signature_probe_fail_closed(self):
        responses = {
            "/sys/class/dmi/id/product_name": preflight.PRODUCT,
            "/proc/cmdline": "boot=casper lunara.installer=preflight",
            "/sys/class/block/vda/serial": preflight.SERIAL,
        }
        with ExitStack() as stack:
            stack.enter_context(patch.object(preflight, "read", side_effect=responses.__getitem__))
            stack.enter_context(patch.object(preflight.Path, "is_dir", return_value=True))
            stack.enter_context(patch.object(preflight.Path, "lstat",
                                             return_value=SimpleNamespace(st_mode=stat.S_IFBLK)))
            stack.enter_context(patch.object(preflight.subprocess, "check_output", side_effect=[
                "overlay\n", json.dumps({"blockdevices": [disk(), {"type": "rom"}]}),
                "overlay\n", json.dumps({"blockdevices": [disk()]})
            ]))
            settle = stack.enter_context(patch.object(preflight.subprocess, "check_call"))
            probe = stack.enter_context(patch.object(preflight.subprocess, "run", side_effect=[
                subprocess.CompletedProcess([], 2, "", ""),
                subprocess.CompletedProcess([], 8, "", ""),
            ]))
            report = preflight.preflight()
            self.assertEqual(report["result"], "preflight-ok")
            settle.assert_called_once_with(["/usr/bin/udevadm", "settle", "--timeout=15"], timeout=20)
            self.assertEqual(report["target"], "/dev/vda")
            self.assertIs(report["writes_performed"], False)
            self.assertEqual(probe.call_args.args[0], ["/usr/sbin/blkid", "-p", "-o", "export", "/dev/vda"])
            with self.assertRaisesRegex(preflight.Refused, "ambiguous signature"):
                preflight.preflight()


if __name__ == "__main__":
    unittest.main()
