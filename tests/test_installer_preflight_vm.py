"""Validate the serial acceptance criteria and QEMU disk arguments without QEMU."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

PATH = Path(__file__).resolve().with_name("installer-preflight-vm.py")
spec = importlib.util.spec_from_file_location("preflight_vm", PATH)
vm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vm)


def report(**changes):
    return {"schema": 1, "result": "preflight-ok", "target": "/dev/vda",
            "size_bytes": vm.DISK_BYTES, "firmware": "uefi", "writes_performed": False} | changes


class InstallerVMHarnessTests(unittest.TestCase):
    def test_requires_exact_guest_report_and_no_failure_marker(self):
        positive = "[systemd] " + vm.MARKER + json.dumps(report())
        self.assertEqual(vm.parse_report("Booting\n" + positive), report())
        for serial in ("not ready", positive + "\n" + positive, positive + "\n" + vm.FAILED,
                       vm.MARKER + json.dumps(report(writes_performed=0)),
                       vm.MARKER + json.dumps(report(target="/dev/sda"))):
            with self.subTest(serial=serial), self.assertRaises(RuntimeError):
                vm.parse_report(serial)

    def test_only_readonly_media_and_fixture_disk_are_passed(self):
        iso, image, variables = (Path("/test") / f for f in ("fixture.iso", "blank.raw", "vars.fd"))
        args = vm.commands(iso, image, variables, "tcg")
        nodes = [json.loads(args[i + 1]) for i, flag in enumerate(args) if flag == "-blockdev"]
        self.assertEqual([(node["node-name"], node["file"]["filename"], node["read-only"])
                          for node in nodes],
                         [("livemedia", str(iso), True), ("installfixture", str(image), False)])
        self.assertTrue(all(node["driver"] == "raw" for node in nodes))
        self.assertEqual(args[args.index("-nic") + 1], "none")
        self.assertNotIn("-virtfs", args)
        self.assertEqual(args.count("-drive"), 2)  # firmware + temporary vars only

    def test_two_disk_fixture_requires_refusal_and_attaches_only_a_local_spare(self):
        disks = [{"path": "/dev/vda", "type": "disk"}, {"path": "/dev/vdb", "type": "disk"}]
        log = vm.INVENTORY_REFUSAL + json.dumps(disks) + "\n" + vm.FAILED + " status=2"
        result = vm.parse_second_disk_refusal(log)
        self.assertEqual(result["disks"], ["/dev/vda", "/dev/vdb"])
        self.assertFalse(result["writes_performed"])
        for bad in (log.replace("/dev/vdb", "/dev/sdc"), log.replace("status=2", "status=20"),
                    log + "\n" + vm.MARKER + json.dumps(report())):
            with self.subTest(bad=bad), self.assertRaises(RuntimeError):
                vm.parse_second_disk_refusal(bad)
        iso, image, variables, spare = (Path("/test") / f for f in
                                         ("fixture.iso", "blank.raw", "vars.fd", "spare.raw"))
        args = vm.commands(iso, image, variables, "tcg", spare=spare)
        nodes = [json.loads(args[i + 1]) for i, flag in enumerate(args) if flag == "-blockdev"]
        self.assertEqual(nodes[-1]["file"]["filename"], str(spare))
        self.assertEqual(len(nodes), 3)
        self.assertNotIn("-virtfs", args)

    def test_admission_requires_the_exact_archive_and_rejects_write_markers(self):
        manifest = {"sha256": "a" * 64, "kernel_version": "1-fixture"}
        admission = {"schema": 1, "result": "admission-ok", "target": "/dev/vda",
                     "size_bytes": vm.DISK_BYTES, "writes_performed": False,
                     "payload_sha256": "a" * 64, "kernel_version": "1-fixture"}
        serial = vm.ADMISSION_OK + json.dumps(admission)
        self.assertEqual(vm.parse_admission(serial, manifest), admission)
        for bad in (serial.replace("a"*64, "b"*64), serial + "\nLUNARA_INSTALL_TEST_WRITTEN",
                    serial + "\n" + vm.ADMISSION_REFUSED, serial + "\n" + serial):
            with self.subTest(bad=bad), self.assertRaises(RuntimeError):
                vm.parse_admission(bad, manifest)
        self.assertIn("type=1,product=Lunara CI Install Test",
                      vm.commands(Path("iso"), Path("new"), Path("vars"), "tcg", admission=True))

    def test_sparse_disk_creation_is_exclusive(self):
        with tempfile.TemporaryDirectory() as work:
            disk = Path(work) / "blank.raw"
            vm.create_sparse_disk(disk)
            self.assertEqual(disk.stat().st_size, vm.DISK_BYTES)
            with self.assertRaises(FileExistsError):
                vm.create_sparse_disk(disk)


if __name__ == "__main__":
    unittest.main()
