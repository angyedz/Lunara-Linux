"""Fixture-only tests for the storage/boot witness; no device access."""
from copy import deepcopy
import importlib.util
import io
from pathlib import Path
import struct
import unittest

SOURCE = Path(__file__).resolve().parents[1] / "installer/calamares-write/postwrite-check.py"
SPEC = importlib.util.spec_from_file_location("postwrite", SOURCE)
CHECK = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CHECK)

TARGET = Path("/tmp/calamares-fixture-root")
ROOT = "12345678-9abc-def0-1234-56789abcdef0"
ESP = "ABCD-1234"
VERSION = "7.0.0-48-generic"


class PostwriteContract(unittest.TestCase):
    def setUp(self):
        def partition(number, fs, uuid, parttype=None):
            return {"path": f"/dev/vda{number}", "type": "part", "pkname": "vda",
                    "fstype": fs, "uuid": uuid, "parttype": parttype, "ro": False}

        self.inventory = {"blockdevices": [
            {"type": "rom", "path": "/dev/sr0", "ro": True},
            {"type": "disk", "path": "/dev/vda", "size": CHECK.SIZE, "serial": "lunara-install-ci",
             "ro": False, "pttype": "gpt", "children": [
                 partition(1, "vfat", ESP, CHECK.ESP_TYPE), partition(2, "ext4", ROOT)
             ]},
        ]}
        self.root = {"source": "/dev/vda2", "target": str(TARGET), "fstype": "ext4", "uuid": ROOT}
        self.esp = {"source": "/dev/vda1", "target": str(TARGET / "boot/efi"), "fstype": "vfat", "uuid": ESP}
        self.fstab = f"UUID={ROOT} / ext4 defaults 0 1\nUUID={ESP} /boot/efi vfat defaults 0 2\n"
        self.kernel = f"  linux /boot/vmlinuz-{VERSION} root=UUID={ROOT} ro\n"
        self.initrd = f"  initrd /boot/initrd.img-{VERSION}\n"
        self.grub = "menuentry 'Lunara Linux' {\n" + self.kernel + self.initrd + "}\n"

    def test_exact_mounts_and_configuration(self):
        self.assertEqual(CHECK.validate_mounts(self.inventory, self.root, self.esp, TARGET), (ROOT, ESP))
        CHECK.validate_fstab(self.fstab, ROOT, ESP)
        CHECK.validate_grub(self.grub, VERSION, ROOT)

    def test_refuses_wrong_or_extra_disk_even_with_locally_plausible_mounts(self):
        variants = [deepcopy(self.inventory) for _ in range(3)]
        variants[0]["blockdevices"].append({"type": "disk", "path": "/dev/vdb"})
        variants[1]["blockdevices"][1]["serial"] = "regular-nvme-drive"
        variants[2]["blockdevices"][0]["ro"] = False
        for data in variants:
            with self.subTest(data=data), self.assertRaises(ValueError):
                CHECK.validate_mounts(data, self.root, self.esp, TARGET)

    def test_refuses_different_esp_partition_or_reported_uuid(self):
        for root, esp in ((self.root, dict(self.esp, source="/dev/vda2")),
                          (dict(self.root, uuid="deadbeef-0000-0000-0000-000000000000"), self.esp)):
            with self.subTest(root=root, esp=esp), self.assertRaises(ValueError):
                CHECK.validate_mounts(self.inventory, root, esp, TARGET)
        self.inventory["blockdevices"][1]["children"][0]["parttype"] = "not-esp"
        with self.assertRaises(ValueError):
            CHECK.validate_mounts(self.inventory, self.root, self.esp, TARGET)

    def test_refuses_fstab_mismatch_and_unexpected_mount(self):
        for text in (self.fstab.replace(ESP, "1234-5678"),
                     self.fstab + "/dev/vdb /home ext4 defaults 0 2\n",
                     self.fstab.replace("defaults", "defaults,nofail")):
            with self.subTest(text=text), self.assertRaises(ValueError):
                CHECK.validate_fstab(text, ROOT, ESP)

    def test_neither_split_or_unclosed_menu_nor_casper_counts(self):
        split = "menuentry 'one' {\n" + self.kernel + "}\nmenuentry 'two' {\n" + self.initrd + "}\n"
        extra_argument = self.grub.replace(" ro", " root=UUID=wrong ro")
        for text in (split, self.grub.rstrip("\n}"), self.grub + "linux /live boot=casper\n", extra_argument):
            with self.subTest(text=text), self.assertRaises(ValueError):
                CHECK.validate_grub(text, VERSION, ROOT)

    def test_fallback_requires_real_efi_header_shape_not_just_mz(self):
        data = bytearray(64 + 94)
        data[:2] = b"MZ"
        struct.pack_into("<I", data, 60, 64)
        data[64:68] = b"PE\0\0"
        struct.pack_into("<H", data, 64 + 4, 0x8664)
        struct.pack_into("<H", data, 64 + 24, 0x20b)
        struct.pack_into("<H", data, 64 + 92, 10)
        CHECK.validate_efi(io.BytesIO(data))
        struct.pack_into("<H", data, 64 + 92, 3)
        with self.assertRaises(ValueError):
            CHECK.validate_efi(io.BytesIO(data))
