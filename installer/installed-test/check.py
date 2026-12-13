#!/usr/bin/env python3
"""Read-only acceptance probe for the installed root in the disposable Lunara VM."""

import argparse
import configparser
import json
import os
from pathlib import Path
import pwd
import re
import subprocess
import sys
import time

PRODUCT = "Lunara CI Install Test"
TOKEN = "lunara.installer=installed-test"
USER = "lunara-install"
DISK = "/dev/vda"
SIZE = 16 * 1024**3
SERIAL = "lunara-install-ci"
ESP_TYPE = "c12a7328-f81f-11d2-ba4b-00a0c93ec93b"
HELPER = "/usr/lib/lunara/installed-test-verify-x11"
TIMEOUT = 180


class Refused(ValueError):
    pass


class Waiting(RuntimeError):
    pass


def require(condition, reason):
    if not condition:
        raise Refused(reason)


def output(*args, timeout=12):
    return subprocess.check_output(args, text=True, timeout=timeout, stderr=subprocess.STDOUT).strip()


def check_vm():
    require(os.geteuid() == 0, "root needed to inspect the installed guest")
    require(Path("/sys/class/dmi/id/product_name").read_text().strip() == PRODUCT,
            "wrong SMBIOS product")
    require(Path("/sys/firmware/efi").is_dir(), "not a UEFI boot")
    tokens = Path("/proc/cmdline").read_text().split()
    require([part for part in tokens if part.startswith("lunara.installer=")] == [TOKEN],
            "missing or conflicting installed-test token")
    require(not any(part.startswith("boot=casper") for part in tokens),
            "Casper boot options remain in the installed kernel command line")


def validate_storage(inventory, root_mount, esp_mount):
    devices = inventory["blockdevices"]
    require(isinstance(devices, list)
            and not any(device["type"] not in ("disk", "loop") for device in devices),
            "unexpected block device or live optical media is attached")
    disks = [device for device in devices if device["type"] == "disk"]
    require(len(disks) == 1, "expected exactly one whole disk")
    disk = disks[0]
    require(disk["path"] == DISK and disk["serial"] == SERIAL and disk["size"] == SIZE
            and disk["ro"] is False and disk["pttype"] == "gpt",
            "whole disk does not match the GPT fixture")
    require(Path(root_mount["source"]).name != Path(esp_mount["source"]).name,
            "root and ESP must be distinct partitions")
    require(root_mount["target"] == "/" and root_mount["fstype"] == "ext4"
            and esp_mount["target"] == "/boot/efi" and esp_mount["fstype"] == "vfat",
            "expected ext4 installed root and separately mounted vfat ESP")
    parts = {part["path"]: part for part in disk.get("children", [])}
    require(len(parts) == 2, "expected exactly two fixture partitions")
    root, esp = parts.get(root_mount["source"]), parts.get(esp_mount["source"])
    require(root is not None and esp is not None, "root or ESP is not on the fixture disk")
    require(all(part["type"] == "part" and part["pkname"] == "vda"
                and part["ro"] is False and not part.get("children") for part in (root, esp)),
            "unexpected fixture partition topology")
    require(re.fullmatch(r"/dev/vda[1-9][0-9]*", root["path"])
            and re.fullmatch(r"/dev/vda[1-9][0-9]*", esp["path"])
            and esp["parttype"].lower() == ESP_TYPE, "expected a real EFI System Partition")


def live_mount(target):
    result = json.loads(output(
        "/usr/bin/findmnt", "--json", "--list", "--output", "SOURCE,FSTYPE,TARGET",
        "--mountpoint", target,
    ))
    mounts = result["filesystems"]
    require(len(mounts) == 1, f"expected one mount for {target}")
    return mounts[0]


def check_storage():
    inventory = json.loads(output("/usr/bin/lsblk", "--json", "--tree", "--bytes",
                                  "--output", "PATH,TYPE,SIZE,RO,SERIAL,PTTYPE,PKNAME,PARTTYPE"))
    validate_storage(inventory, live_mount("/"), live_mount("/boot/efi"))
    require(not Path("/dev/sr0").exists(), "live optical drive is still present")


def validate_sddm(paths):
    for path in paths:
        if not path.exists() and not path.is_symlink():
            continue
        require(path.is_file() and not path.is_symlink(), f"unsafe SDDM configuration: {path}")
        config = configparser.ConfigParser(interpolation=None)
        with path.open(encoding="utf-8") as stream:
            config.read_file(stream)
        require(not config.get("Autologin", "User", fallback="").strip(),
                f"SDDM autologin is configured: {path}")


def check_sddm():
    # Reject any autologin, even an overridden fragment, for this test fixture.
    directories = (Path("/usr/lib/sddm/sddm.conf.d"), Path("/usr/local/lib/sddm/sddm.conf.d"),
                   Path("/etc/sddm.conf.d"))
    validate_sddm([Path("/etc/sddm.conf"), *(path for directory in directories
                                           for path in sorted(directory.glob("*.conf")))])


def parse_properties(text):
    return dict(line.split("=", 1) for line in text.splitlines() if "=" in line)


def validate_session(properties, uid):
    wanted = {"User": str(uid), "Name": USER, "Service": "sddm", "Seat": "seat0",
              "Remote": "no", "Active": "yes", "Class": "user", "Type": "x11"}
    return all(properties.get(field) == value for field, value in wanted.items()) and re.fullmatch(
        r":[0-9]{1,3}", properties.get("Display", "")
    ) is not None


def session_display(uid):
    sessions = output("/usr/bin/loginctl", "list-sessions", "--no-legend", "--no-pager")
    for line in sessions.splitlines():
        fields = line.split()
        if not fields or not re.fullmatch(r"[a-zA-Z0-9]+", fields[0]):
            continue
        session = fields[0]
        props = parse_properties(output("/usr/bin/loginctl", "show-session", session, "--no-pager"))
        if validate_session(props, uid):
            return props["Display"]
    raise Waiting("no active local non-autologin SDDM X11 session")


def verify_panel(uid, display):
    pids = output("/usr/bin/pgrep", "-u", str(uid), "-x", "kwin_x11").split()
    output("/usr/bin/pgrep", "-u", str(uid), "-x", "plasmashell")
    for pid in pids:
        if not pid.isdecimal():
            continue
        process = Path("/proc") / pid
        try:
            if process.stat().st_uid != uid:
                continue
            with (process / "environ").open("rb") as stream:
                raw = stream.read(65537)
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            continue
        if len(raw) > 65536:
            continue
        env = dict(item.split(b"=", 1) for item in raw.split(b"\0") if b"=" in item)
        authority = os.fsdecode(env.get(b"XAUTHORITY", b""))
        if env.get(b"DISPLAY") != display.encode("ascii") or not Path(authority).is_absolute():
            continue
        # The X11 verifier opens the session's authority file as the session
        # user, never as the root acceptance service.
        report = output("/usr/sbin/runuser", "-u", USER, "--", "/usr/bin/env", "-i",
                        "PATH=/usr/bin:/bin", f"DISPLAY={display}", f"XAUTHORITY={authority}",
                        "/usr/bin/python3", HELPER, "panel", timeout=18)
        if re.fullmatch(r"panel: verified mapped window 0x[a-fA-F0-9]+", report):
            return
    raise Waiting("no verified mapped KDE panel on the matching display")


def wait_for_login(uid, timeout=TIMEOUT):
    deadline = time.monotonic() + timeout
    reason = "normal KDE login never became ready"
    while time.monotonic() < deadline:
        try:
            verify_panel(uid, session_display(uid))
            return
        except (Waiting, subprocess.SubprocessError) as error:
            reason = str(error)
        time.sleep(2)
    raise Refused(f"timed out waiting for verified KDE login: {reason}")


def acceptance():
    check_vm()
    check_storage()
    check_sddm()
    require(re.fullmatch(r"[a-f0-9]{32}", Path("/etc/machine-id").read_text().strip()) is not None,
            "installed machine ID is not initialized")
    user = pwd.getpwnam(USER)
    require(1000 <= user.pw_uid < 60000 and user.pw_dir == f"/home/{USER}"
            and user.pw_shell in ("/bin/sh", "/bin/bash", "/usr/bin/bash"),
            "invalid regular test account")
    require(Path(user.pw_dir).stat().st_uid == user.pw_uid, "test account home has wrong owner")
    wait_for_login(user.pw_uid)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--disposable-installed-test", action="store_true", required=True)
    parser.parse_args(argv)
    try:
        acceptance()
    except (OSError, ValueError, KeyError, TypeError, AttributeError,
            configparser.Error, subprocess.SubprocessError) as error:
        print(f"LUNARA_INSTALLED_BOOT_FAILED: {error}", file=sys.stderr, flush=True)
        return 2
    print("LUNARA_INSTALLED_BOOT_OK", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
