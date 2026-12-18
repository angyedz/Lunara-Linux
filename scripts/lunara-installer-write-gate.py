#!/usr/bin/env python3
"""Read-only admission check for the future destructive disposable-VM test."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

PRODUCT = "Lunara CI Install Test"
TOKEN = "lunara.installer=calamares-test"
PAYLOAD = Path("/cdrom/lunara-installer")
DISK_BYTES = 16 * 1024**3
NET = Path("/sys/class/net")
MAX_META = 16 * 1024
MAX_IMAGE = 8 * 1024**3

# Reuse the preflight's disk inventory/serial/signature expectations, without
# changing the existing read-only ISO's distinct VM identity or entry point.
sibling = Path(__file__).resolve().with_name("lunara-installer-preflight.py")
spec = importlib.util.spec_from_file_location("preflight", sibling)
preflight = importlib.util.module_from_spec(spec)
old_bytecode_policy = sys.dont_write_bytecode
try:
    sys.dont_write_bytecode = True
    spec.loader.exec_module(preflight)
finally:
    sys.dont_write_bytecode = old_bytecode_policy

TARGET = preflight.TARGET
require = preflight.require


def checked_output(args):
    return subprocess.check_output(args, text=True, timeout=15).strip()


def check_vm():
    require(preflight.read("/sys/class/dmi/id/product_name") == PRODUCT,
            "wrong SMBIOS product for the disposable write fixture")
    cmdline = preflight.read("/proc/cmdline").split()
    require([value for value in cmdline if value.startswith("lunara.installer=")] == [TOKEN]
            and [value for value in cmdline if value.startswith("boot=")] == ["boot=casper"],
            "missing or conflicting installer-write boot marker")
    require(Path("/sys/firmware/efi").is_dir(), "the disposable VM must boot in UEFI mode")
    require(os.geteuid() == 0, "root required to read fixture disk signatures")
    require(checked_output(
        ["/usr/bin/findmnt", "--noheadings", "--output", "FSTYPE", "--target", "/"]
    ) == "overlay", "root is not the expected Casper live overlay")


def check_offline():
    interfaces = {entry.name for entry in NET.iterdir()}
    require(interfaces == {"lo"}, "expected no network interface except loopback")


def check_blank():
    subprocess.check_call(["/usr/bin/udevadm", "settle", "--timeout=15"], timeout=20)
    node = Path(TARGET).lstat()
    require(stat.S_ISBLK(node.st_mode), "expected a real, non-symlink test block device")
    sysname = "/sys/class/block/vda"
    require(preflight.read(sysname + "/dev") == f"{os.major(node.st_rdev)}:{os.minor(node.st_rdev)}",
            "device node does not match the VirtIO sysfs identity")
    inventory = json.loads(checked_output([
        "/usr/bin/lsblk", "--json", "--tree", "--bytes",
        "--output", "NAME,PATH,TYPE,SIZE,RO,RM,MOUNTPOINTS,FSTYPE,PTTYPE",
    ]))
    size = preflight.inspect_disk(inventory, preflight.read(sysname + "/serial"))
    require(size == DISK_BYTES, "expected the exact 16 GiB disposable test disk")
    probe = subprocess.run(
        ["/usr/sbin/blkid", "-p", "-o", "export", TARGET], text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=15, check=False,
    )
    require(probe.returncode == 2 and not probe.stdout and not probe.stderr,
            "test disk has a recognized or ambiguous signature, or could not be probed")
    return size


def check_media():
    fields = checked_output(
        ["/usr/bin/findmnt", "--noheadings", "--output", "SOURCE,FSTYPE,OPTIONS,TARGET",
         "--target", str(PAYLOAD.parent)]
    ).split()
    require(len(fields) == 4 and fields[0] == "/dev/sr0" and fields[1] == "iso9660"
            and "ro" in fields[2].split(",") and fields[3] == str(PAYLOAD.parent),
            "payload is not on the read-only Casper CD-ROM")


def regular(path, owner):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == owner and not info.st_mode & 0o022,
            "payload media metadata is not a trusted regular file: " + path.name)
    return info


def metadata(path, owner):
    regular(path, owner)
    with path.open("rb") as stream:
        raw = stream.read(MAX_META + 1)
    require(len(raw) <= MAX_META, "payload metadata exceeds its size limit")
    return raw.decode("utf-8")


def verify_payload(directory, owner=0):
    info = directory.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == owner and not info.st_mode & 0o022,
            "payload directory is not trusted")
    manifest = json.loads(metadata(directory / "manifest.json", owner))
    require(isinstance(manifest, dict) and type(manifest.get("schema")) is int
            and manifest["schema"] == 1 and manifest.get("image") == "filesystem.squashfs",
            "invalid installer payload manifest")
    version = manifest.get("kernel_version")
    require(isinstance(version, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.+~_-]{0,127}", version)
            and manifest.get("kernel") == "boot/vmlinuz-" + version
            and manifest.get("initrd") == "boot/initrd.img-" + version,
            "installer manifest does not describe matching kernel and initramfs")
    digest = manifest.get("sha256")
    require(isinstance(digest, str) and re.fullmatch(r"[a-f0-9]{64}", digest),
            "invalid installer payload digest")
    checksum = metadata(directory / "SHA256SUMS", owner)
    require(checksum == digest + "  filesystem.squashfs\n",
            "installer manifest and SHA256SUMS disagree")
    image = directory / "filesystem.squashfs"
    length = manifest.get("size_bytes")
    require(type(length) is int and 0 < length <= MAX_IMAGE
            and regular(image, owner).st_size == length,
            "installer payload length does not match the manifest")
    with image.open("rb") as stream:
        require(stream.read(4) == b"hsqs", "installer payload is not a SquashFS image")
        stream.seek(0)
        require(hashlib.file_digest(stream, "sha256").hexdigest() == digest,
                "installer payload digest does not match the manifest")
    return {"kernel_version": version, "payload_sha256": digest}


def admission():
    check_vm()
    check_offline()
    check_media()
    payload = verify_payload(PAYLOAD)
    # With a potentially long payload hash complete, check disk eligibility last.
    size = check_blank()
    return {"schema": 1, "result": "admission-ok", "target": TARGET, "size_bytes": size,
            "writes_performed": False, **payload}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--disposable-install-test", action="store_true", required=True)
    parser.add_argument("--check-only", action="store_true", required=True,
                        help="report readiness without launching Calamares or writing")
    parser.parse_args()
    try:
        # Distinct diagnostic marker: neither evidence of a write nor a boot.
        print("LUNARA_INSTALL_TEST_ADMISSION_OK " + json.dumps(admission(), sort_keys=True))
    except (preflight.Refused, OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"LUNARA_INSTALL_TEST_REFUSED: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
