#!/usr/bin/env python3
"""Read-only preflight for a deliberately marked, disposable Lunara UEFI VM."""
import argparse
import json
from pathlib import Path
import stat
import subprocess
import sys

PRODUCT = "Lunara Installer CI"
SERIAL = "lunara-install-ci"
TARGET = "/dev/vda"
MIN_BYTES = 12 * 1024**3


class Refused(Exception):
    """The disposable environment or disk could not be established."""


def require(condition, reason):
    if not condition:
        raise Refused(reason)


def read(path):
    return Path(path).read_text(encoding="utf-8").strip()


def inspect_disk(inventory, serial):
    require(serial == SERIAL, "VirtIO disk serial does not match the test fixture")
    require(isinstance(inventory, dict), "invalid lsblk inventory")
    devices = inventory.get("blockdevices")
    require(isinstance(devices, list)
            and all(isinstance(item, dict) for item in devices), "invalid lsblk inventory")
    disks = [item for item in devices if item.get("type") == "disk"]
    if len(disks) != 1:
        summary = [{key: item.get(key) for key in ("name", "path", "type", "rm", "size")}
                   for item in devices]
        raise Refused("expected exactly one whole disk in the disposable VM; "
                      "lsblk inventory: " + json.dumps(summary, sort_keys=True))
    disk = disks[0]
    require(disk.get("path") == TARGET, "expected the sole test disk at /dev/vda")
    require(disk.get("ro") is False and disk.get("rm") is False,
            "test disk is read-only, removable or missing its flags")
    require(all(key in disk for key in ("fstype", "pttype", "mountpoints")),
            "required disk signature or mount metadata is missing")
    size = disk.get("size")
    require(type(size) is int and size >= MIN_BYTES, "test disk must be at least 12 GiB")
    mounts = disk["mountpoints"]
    require(isinstance(mounts, list) and not any(mounts),
            "test disk has a mountpoint or mount state is unknown")
    require(disk["fstype"] is None and disk["pttype"] is None
            and disk.get("children", []) == [],
            "test disk already has a filesystem, partition table or child device")
    return size


def preflight():
    # Fail before any block-device inspection on a normal boot or real host.
    require(read("/sys/class/dmi/id/product_name") == PRODUCT,
            "the VM does not carry the Lunara Installer CI product marker")
    cmdline = read("/proc/cmdline").split()
    require("boot=casper" in cmdline and "lunara.installer=preflight" in cmdline,
            "boot the Lunara live media with lunara.installer=preflight")
    require(Path("/sys/firmware/efi").is_dir(), "the disposable VM must boot in UEFI mode")
    require(subprocess.check_output(
        ["/usr/bin/findmnt", "--noheadings", "--output", "FSTYPE", "--target", "/"],
        text=True, timeout=5,
    ).strip() == "overlay", "root is not the expected live overlay")

    # Device nodes can exist before udev has finished assigning their metadata.
    subprocess.check_call(["/usr/bin/udevadm", "settle", "--timeout=15"], timeout=20)
    require(stat.S_ISBLK(Path(TARGET).lstat().st_mode), "test disk path is not a block device")
    serial = read("/sys/class/block/vda/serial")
    inventory = json.loads(subprocess.check_output([
        "/usr/bin/lsblk", "--json", "--tree", "--bytes",
        "--output", "NAME,PATH,TYPE,SIZE,RO,RM,MOUNTPOINTS,FSTYPE,PTTYPE",
    ], text=True, timeout=10))
    size = inspect_disk(inventory, serial)

    # blkid low-level probe distinguishes known signatures and ambiguous data.
    # This command reads the device, does not mount it, and does not use a cache.
    probe = subprocess.run(
        ["/usr/sbin/blkid", "-p", "-o", "export", TARGET], text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=15, check=False,
    )
    require(probe.returncode == 2 and not probe.stdout and not probe.stderr,
            "disk has a recognized or ambiguous signature, or could not be safely probed")
    return {"schema": 1, "result": "preflight-ok", "target": TARGET,
            "size_bytes": size, "firmware": "uefi", "writes_performed": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--disposable-vm", action="store_true", required=True,
                        help="confirm this is a purpose-made, file-backed throwaway VM")
    parser.parse_args()
    try:
        # blkid must be able to read the test device. No elevated action is spawned.
        print(json.dumps(preflight(), sort_keys=True))
    except (Refused, OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"Installer preflight refused: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
