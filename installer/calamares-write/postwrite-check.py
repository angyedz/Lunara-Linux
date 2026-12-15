#!/usr/bin/env python3
"""Read-only witness for a future disposable Calamares write fixture."""
import json
from pathlib import Path
import re
import runpy
import shlex
import stat
import struct
import subprocess
import sys

SIZE = 16 * 1024**3
ESP_TYPE = "c12a7328-f81f-11d2-ba4b-00a0c93ec93b"
ROOT_UUID = r"[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}"
FAT_UUID = r"[a-fA-F0-9]{4}-[a-fA-F0-9]{4}"
GATE = "/usr/lib/lunara/lunara-installer-write-gate.py"
LIVE_FILES = (
    "etc/sddm.conf.d/99-lunara-preview.conf", "etc/systemd/system/lunara-smoke.service",
    "etc/systemd/system/lunara-installer-admission.service",
    "etc/systemd/system/lunara-installer-preflight.service",
    "etc/systemd/system/lunara-desktop-ready.service",
    "etc/systemd/system/lunara-live-tty.service",
    "etc/xdg/autostart/lunara-setup-preview.desktop",
)


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def validate_mounts(inventory, root_mount, esp_mount, target):
    devices = inventory["blockdevices"]
    require(isinstance(devices, list) and all(item["type"] in ("disk", "loop", "rom") for item in devices),
            "unexpected block device topology")
    optical = [item for item in devices if item["type"] == "rom"]
    require(len(optical) == 1 and optical[0]["path"] == "/dev/sr0" and optical[0]["ro"] is True,
            "expected one read-only fixture CD-ROM")
    disks = [item for item in devices if item["type"] == "disk"]
    require(len(disks) == 1, "expected exactly one fixture disk")
    disk = disks[0]
    require(disk["path"] == "/dev/vda" and disk["serial"] == "lunara-install-ci"
            and type(disk["size"]) is int and disk["size"] == SIZE and disk["ro"] is False
            and disk["pttype"] == "gpt", "fixture disk identity mismatch")
    children = disk.get("children", [])
    parts = {item["path"]: item for item in children}
    require(len(children) == len(parts) == 2, "expected exactly two fixture partitions")
    require(root_mount["source"] != esp_mount["source"], "root and ESP must be distinct")
    for item, name, fs, uuid_pattern in (
        (root_mount, str(target), "ext4", ROOT_UUID),
        (esp_mount, str(target / "boot/efi"), "vfat", FAT_UUID),
    ):
        part = parts.get(item["source"])
        require(part and re.fullmatch(r"/dev/vda[1-9][0-9]*", part["path"])
                and part["type"] == "part" and part["pkname"] == "vda"
                and part["ro"] is False and not part.get("children"), "mount is not a fixture partition")
        uuid = item.get("uuid") or ""
        require(item["target"] == name and item["fstype"] == fs and re.fullmatch(uuid_pattern, uuid)
                and part.get("fstype") == fs and (part.get("uuid") or "").lower() == uuid.lower(),
                "unexpected mount or UUID")
    require((parts[esp_mount["source"]].get("parttype") or "").lower() == ESP_TYPE,
            "vfat mount is not on the GPT EFI System Partition")
    return root_mount["uuid"], esp_mount["uuid"]


def validate_fstab(text, root_uuid, esp_uuid):
    expected = {"/": (root_uuid, "ext4"), "/boot/efi": (esp_uuid, "vfat")}
    seen = set()
    for line in text.splitlines():
        bits = line.split("#", 1)[0].split()
        if not bits:
            continue
        require(len(bits) == 6 and bits[1] in expected and bits[1] not in seen,
                "unexpected or duplicate installed fstab entry")
        uuid, fs = expected[bits[1]]
        options = set(bits[3].split(","))
        require(bits[0].lower() == f"uuid={uuid.lower()}" and bits[2] == fs
                and not ({"noauto", "nofail"} & options)
                and all(part.isascii() and part.isdecimal() for part in bits[4:]),
                "fstab does not match required UUID mount")
        seen.add(bits[1])
    require(seen == expected.keys(), "fstab omits a required mount")


def validate_grub(text, version, root_uuid):
    """Recognize matching simple menu stanzas, not arbitrary GRUB scripts."""
    entry = None
    valid = False
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        require("boot=casper" not in line, "live Casper boot flag survived on the target")
        if re.match(r"menuentry\s", line) and line.endswith("{"):
            entry = {"kernels": [], "initrds": []}
        elif line == "}" and entry is not None:
            kernels, initrds = entry["kernels"], entry["initrds"]
            if len(kernels) == len(initrds) == 1:
                linux, ramdisk = kernels[0], initrds[0]
                root = [part.lower() for part in linux[2:] if part.startswith("root=")]
                valid |= (len(linux) >= 3 and linux[1] == f"/boot/vmlinuz-{version}"
                          and root == [f"root=UUID={root_uuid}".lower()]
                          and f"/boot/initrd.img-{version}" in ramdisk[1:])
            entry = None
        elif entry is not None and re.match(r"(linux|linuxefi|initrd|initrdefi)\s", line):
            fields = shlex.split(line)
            entry["kernels" if fields[0] in ("linux", "linuxefi") else "initrds"].append(fields)
    require(valid, "no complete target GRUB menu entry matches kernel, root, and initramfs")


def validate_efi(stream):
    header = stream.read(64)
    require(len(header) == 64 and header[:2] == b"MZ", "missing PE EFI fallback header")
    pe = int.from_bytes(header[60:64], "little")
    require(64 <= pe < 1024**2, "invalid PE EFI header offset")
    stream.seek(pe)
    image = stream.read(94)
    require(len(image) == 94 and image[:4] == b"PE\0\0"
            and struct.unpack_from("<H", image, 4)[0] == 0x8664
            and struct.unpack_from("<H", image, 24)[0] == 0x20b
            and struct.unpack_from("<H", image, 92)[0] == 10,
            "fallback file is not an x86-64 EFI application")


def regular(target, name, maximum=None):
    path = target / name
    require(path.resolve(strict=True) == path, f"symlink in installed path: {name}")
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022
            and info.st_size > 0 and (maximum is None or info.st_size <= maximum),
            f"unsafe, empty, or oversized installed file: {name}")
    return path


def mount(target):
    doc = json.loads(subprocess.check_output(
        ["/usr/bin/findmnt", "--json", "--list", "--output", "SOURCE,FSTYPE,TARGET,UUID",
         "--mountpoint", str(target)], text=True, timeout=15))
    require(len(doc["filesystems"]) == 1, "expected exactly one fixture mount")
    return doc["filesystems"][0]


def verify(target):
    gate = runpy.run_path(GATE)
    gate["check_vm"]()
    gate["check_media"]()
    payload = gate["verify_payload"](gate["PAYLOAD"])
    require(target.is_absolute() and target.resolve(strict=True) == target
            and target.parent == Path("/tmp"), "expected real Calamares mount beneath /tmp")
    inventory = json.loads(subprocess.check_output(
        ["/usr/bin/lsblk", "--json", "--tree", "--bytes", "--output",
         "PATH,TYPE,SIZE,RO,SERIAL,PTTYPE,PKNAME,PARTTYPE,FSTYPE,UUID"], text=True, timeout=15))
    root_uuid, esp_uuid = validate_mounts(inventory, mount(target), mount(target / "boot/efi"), target)
    validate_fstab(regular(target, "etc/fstab", 65536).read_text(), root_uuid, esp_uuid)
    version = payload["kernel_version"]
    regular(target, f"boot/vmlinuz-{version}")
    regular(target, f"boot/initrd.img-{version}")
    validate_grub(regular(target, "boot/grub/grub.cfg", 1024**2).read_text(), version, root_uuid)
    with regular(target, "boot/efi/EFI/BOOT/BOOTX64.EFI", 16 * 1024**2).open("rb") as stream:
        validate_efi(stream)
    for name in LIVE_FILES:
        path = target / name
        require(not path.exists() and not path.is_symlink(), f"live-only file on target: {name}")
    return {"schema": 1, "result": "postwrite-checks-only", "installed_boot_verified": False, **payload}


def main():
    if len(sys.argv) != 3 or sys.argv[1] != "--disposable-target-check-only":
        print("usage: postwrite-check.py --disposable-target-check-only ROOT", file=sys.stderr)
        return 2
    try:
        report = verify(Path(sys.argv[2]))
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as error:
        print(f"Lunara fixture postwrite checks refused: {error}", file=sys.stderr)
        return 2
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
