"""Checks that the future write test is never admitted on an unmarked system."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/lunara-installer-write-gate.py"
spec = importlib.util.spec_from_file_location("write_gate", SCRIPT)
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


class InstallerWriteGateTests(unittest.TestCase):
    def test_check_only_and_separate_opt_in_are_required(self):
        for args in ([], ["--disposable-install-test"], ["--check-only"]):
            result = subprocess.run([sys.executable, str(SCRIPT), *args],
                                    text=True, capture_output=True)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, "")
        result = subprocess.run([sys.executable, str(SCRIPT), "--help"],
                                text=True, capture_output=True, check=True)
        self.assertIn("without launching Calamares or writing", " ".join(result.stdout.split()))

    def test_wrong_vm_identity_or_conflicting_boot_tokens_refuse_before_disks(self):
        for product, line in (
            ("Lunara Installer CI", "boot=casper " + gate.TOKEN),
            (gate.PRODUCT, "boot=casper lunara.installer=preflight"),
            (gate.PRODUCT, "boot=casper " + gate.TOKEN + " lunara.installer=preflight"),
            (gate.PRODUCT, "boot=casper boot=local " + gate.TOKEN),
        ):
            with self.subTest(product=product, line=line), \
                    patch.object(gate.preflight, "read", side_effect=[product, line]), \
                    patch.object(gate, "checked_output") as commands:
                with self.assertRaises(gate.preflight.Refused):
                    gate.check_vm()
                commands.assert_not_called()

    def test_media_must_be_exact_readonly_iso_mount(self):
        for report in ("/dev/sr0 iso9660 rw,noexec /cdrom",
                       "/dev/sr1 iso9660 ro /cdrom",
                       "/dev/sr0 iso9660 ro /somewhere",
                       "/dev/vda ext4 ro /cdrom"):
            with self.subTest(media=report), patch.object(gate, "checked_output", return_value=report):
                with self.assertRaisesRegex(gate.preflight.Refused, "read-only Casper"):
                    gate.check_media()
        with patch.object(gate, "checked_output", return_value="/dev/sr0 iso9660 ro,nodev /cdrom"):
            gate.check_media()

    def test_sysfs_identity_mismatch_refuses_before_raw_signature_probe(self):
        dev = SimpleNamespace(st_mode=stat.S_IFBLK, st_rdev=os.makedev(253, 0))
        with patch.object(gate.subprocess, "check_call"), \
                patch.object(gate.Path, "lstat", return_value=dev), \
                patch.object(gate.preflight, "read", return_value="253:1"), \
                patch.object(gate.subprocess, "run") as probe:
            with self.assertRaisesRegex(gate.preflight.Refused, "sysfs identity"):
                gate.check_blank()
            probe.assert_not_called()

    def test_offline_gate_rejects_network_and_missing_loopback_before_media(self):
        for names in (["lo", "eth0"], []):
            with self.subTest(interfaces=names), patch.object(gate, "check_vm"), \
                    patch.object(gate.Path, "iterdir", return_value=[
                        Path(name) for name in names
                    ]), patch.object(gate, "check_media") as media, \
                    patch.object(gate, "check_blank") as disk:
                with self.assertRaisesRegex(gate.preflight.Refused, "except loopback"):
                    gate.admission()
                media.assert_not_called()
                disk.assert_not_called()
        with patch.object(gate.Path, "iterdir", return_value=[Path("lo")]):
            gate.check_offline()

    def test_nonfixture_capacity_refuses_before_raw_signature_probe(self):
        dev = SimpleNamespace(st_mode=stat.S_IFBLK, st_rdev=os.makedev(253, 0))
        for size in (12 * 1024**3, gate.DISK_BYTES - 1, gate.DISK_BYTES + 1):
            disk = {"type": "disk", "path": "/dev/vda", "size": size, "rm": False,
                    "ro": False, "fstype": None, "pttype": None, "mountpoints": [None]}
            with self.subTest(size=size), patch.object(gate.subprocess, "check_call"), \
                    patch.object(gate.Path, "lstat", return_value=dev), \
                    patch.object(gate.preflight, "read",
                                 side_effect=["253:0", "lunara-install-ci"]), \
                    patch.object(gate, "checked_output",
                                 return_value=json.dumps({"blockdevices": [disk]})), \
                    patch.object(gate.subprocess, "run") as probe:
                with self.assertRaisesRegex(gate.preflight.Refused, "exact 16 GiB"):
                    gate.check_blank()
                probe.assert_not_called()

    def test_existing_signature_refuses_on_exact_fixture(self):
        dev = SimpleNamespace(st_mode=stat.S_IFBLK, st_rdev=os.makedev(253, 0))
        disk = {"type": "disk", "path": "/dev/vda", "size": 16 * 1024**3, "rm": False,
                "ro": False, "fstype": None, "pttype": None, "mountpoints": [None]}
        with patch.object(gate.subprocess, "check_call"), \
                patch.object(gate.Path, "lstat", return_value=dev), \
                patch.object(gate.preflight, "read", side_effect=["253:0", "lunara-install-ci"]), \
                patch.object(gate, "checked_output", return_value=json.dumps({"blockdevices": [disk]})), \
                patch.object(gate.subprocess, "run", return_value=subprocess.CompletedProcess(
                    [], 8, "", "")) as probe:
            with self.assertRaisesRegex(gate.preflight.Refused, "ambiguous signature"):
                gate.check_blank()
            self.assertEqual(probe.call_args.args[0], ["/usr/sbin/blkid", "-p", "-o", "export", "/dev/vda"])

    def test_media_fixture_hash_version_size_and_image_must_agree(self):
        # This small byte fixture only tests the checksum and magic gate.
        # It is deliberately not a bootable or unpackable SquashFS.
        with tempfile.TemporaryDirectory() as work:
            media = Path(work)
            data = b"hsqs" + bytes(range(20))
            digest = hashlib.sha256(data).hexdigest()
            manifest = {
                "schema": 1, "image": "filesystem.squashfs", "sha256": digest,
                "size_bytes": len(data), "kernel_version": "7.0.0-1-generic",
                "kernel": "boot/vmlinuz-7.0.0-1-generic", "initrd": "boot/initrd.img-7.0.0-1-generic",
            }
            path = media / "manifest.json"
            image = media / "filesystem.squashfs"
            path.write_text(json.dumps(manifest))
            image.write_bytes(data)
            (media / "SHA256SUMS").write_text(digest + "  filesystem.squashfs\n")
            self.assertEqual(gate.verify_payload(media, owner=os.geteuid()),
                             {"payload_sha256": digest, "kernel_version": "7.0.0-1-generic"})
            path.write_text(json.dumps(manifest | {"initrd": "boot/initrd.img-wrong"}))
            with self.assertRaisesRegex(gate.preflight.Refused, "matching kernel"):
                gate.verify_payload(media, owner=os.geteuid())
            path.write_text(json.dumps(manifest))
            image.write_bytes(data[:-1] + b"x")
            with self.assertRaisesRegex(gate.preflight.Refused, "digest does not match"):
                gate.verify_payload(media, owner=os.geteuid())

    def test_install_plan_is_never_an_enabled_calamares_sequence(self):
        directory = ROOT / "installer/calamares-write"
        plan = json.loads((directory / "plan.json").read_text())
        self.assertEqual(plan["state"], "not-runnable")
        self.assertFalse((directory / "settings.conf").exists())
        self.assertEqual(plan["requires"]["product"], gate.PRODUCT)
        self.assertEqual(plan["requires"]["boot_token"], gate.TOKEN)
        self.assertEqual(plan["module_configs_to_validate"]["partition"]["initialPartitioningChoice"], "none")


if __name__ == "__main__":
    unittest.main()
