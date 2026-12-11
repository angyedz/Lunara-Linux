"""Development-only two-boot test for a specially instrumented Lunara installer ISO."""

import argparse
import contextlib
import json
import os
from pathlib import Path
import selectors
import shutil
import stat
import subprocess
import sys
import tempfile
import time


DISK_BYTES = 16 * 1024**3
CODE = Path("/usr/share/OVMF/OVMF_CODE_4M.fd")
VARS = Path("/usr/share/OVMF/OVMF_VARS_4M.fd")
MENU = b"Lunara installer write test"
LIVE_OK = "LUNARA_INSTALL_TEST_WRITTEN"
INSTALLED_OK = "LUNARA_INSTALLED_BOOT_OK"
REFUSALS = ("LUNARA_INSTALL_TEST_REFUSED", "LUNARA_INSTALL_TEST_FAILED",
            "LUNARA_INSTALLED_BOOT_FAILED")
SERIAL_LIMIT = 8 * 1024**2
INSTALL_TIMEOUT = 1200
BOOT_TIMEOUT = 480
REPORT = "installer-reboot.json"


def raw_node(name, path, read_only=False):
    return json.dumps({
        "node-name": name,
        "driver": "raw",
        "read-only": read_only,
        "file": {"driver": "file", "filename": str(path), "read-only": read_only},
    })


def vm_command(disk, variables, *, iso_fd=None):
    command = [
        "qemu-system-x86_64", "-machine", "pc", "-accel", "tcg", "-m", "3072", "-smp", "2",
        "-no-user-config", "-nodefaults", "-nic", "none", "-display", "none",
        "-monitor", "none", "-serial", "stdio", "-no-reboot", "-boot", "strict=on",
        "-sandbox", "on,obsolete=deny,elevateprivileges=deny,spawn=deny,resourcecontrol=deny",
        "-smbios", "type=1,product=Lunara CI Install Test",
        "-drive", f"if=pflash,format=raw,readonly=on,file={CODE}",
        "-drive", f"if=pflash,format=raw,file={variables}",
        "-device", "VGA",
        "-blockdev", raw_node("installfixture", disk),
        "-device", "virtio-blk-pci,drive=installfixture,serial=lunara-install-ci,"
                   + f"addr=0x5,bootindex={2 if iso_fd is not None else 1}",
    ]
    if iso_fd is not None:
        command += [
            "-add-fd", f"fd={iso_fd},set=1",
            "-blockdev", raw_node("livemedia", "/dev/fdset/1", read_only=True),
            "-device", "ide-cd,drive=livemedia,bootindex=1",
        ]
    return command


@contextlib.contextmanager
def open_iso_readonly(path):
    # O_PATH inspects the final entry without opening a device or following
    # a symlink. Reopen that same verified inode as read-only for QEMU.
    path_fd = os.open(path, os.O_PATH | os.O_NOFOLLOW)
    try:
        info = os.fstat(path_fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size == 0:
            raise ValueError("the test ISO must be a nonempty ordinary file")
        fd = os.open(f"/proc/self/fd/{path_fd}", os.O_RDONLY)
        try:
            yield fd
        finally:
            os.close(fd)
    finally:
        os.close(path_fd)


def create_sparse_disk(path):
    with path.open("xb") as file:
        file.truncate(DISK_BYTES)


def check_written_disk(disk, reference):
    if disk.stat().st_size != DISK_BYTES:
        raise RuntimeError("guest disk image changed size")
    # qemu-img compare: 0 identical, 1 different, other values are errors.
    result = subprocess.run(
        ["qemu-img", "compare", "-f", "raw", "-F", "raw", str(disk), str(reference)],
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=90, check=False,
    )
    if result.returncode == 0:
        raise RuntimeError("guest disk is still blank")
    if result.returncode != 1:
        raise RuntimeError(f"qemu-img could not compare the fixture disks (exit {result.returncode})")


def require_marker(serial, *, live):
    if any(token in serial for token in REFUSALS):
        raise RuntimeError("guest reported installer refusal or failure")
    expected = LIVE_OK if live else INSTALLED_OK
    unexpected = INSTALLED_OK if live else LIVE_OK
    if unexpected in serial or sum(line.strip() == expected for line in serial.splitlines()) != 1:
        raise RuntimeError(f"expected exactly one standalone {expected} marker from this boot")


def boot(command, logfile, *, live, timeout, pass_fds=()):
    deadline = time.monotonic() + timeout
    menu_selected = not live
    tail = b""
    length = 0
    with logfile.open("xb") as log:
        process = subprocess.Popen(
            command, stdin=subprocess.PIPE if live else subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, pass_fds=pass_fds, bufsize=0,
        )
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(process.stdout, selectors.EVENT_READ)
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        if not menu_selected:
                            raise RuntimeError("test-only installer GRUB entry never appeared")
                        raise RuntimeError(f"{logfile.name}: timed out waiting for QEMU to exit")
                    if not selector.select(timeout=min(remaining, 1)):
                        continue
                    data = os.read(process.stdout.fileno(), 65536)
                    if not data:
                        break
                    length += len(data)
                    if length > SERIAL_LIMIT:
                        raise RuntimeError(f"{logfile.name}: serial log exceeded size limit")
                    log.write(data)
                    if not menu_selected:
                        menu_data = tail + data
                        if MENU in menu_data:
                            process.stdin.write(b"i")
                            process.stdin.flush()
                            menu_selected = True
                        tail = menu_data[-(len(MENU) - 1):]
            if process.wait(timeout=max(0.1, deadline - time.monotonic())) != 0:
                raise RuntimeError(f"{logfile.name}: QEMU exited unsuccessfully")
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=10)
            process.stdout.close()
            if process.stdin is not None:
                process.stdin.close()
    if not menu_selected:
        raise RuntimeError("test-only installer GRUB entry never appeared")
    require_marker(logfile.read_text(encoding="utf-8", errors="replace"), live=live)


def run(iso, output):
    if os.geteuid() == 0:
        raise ValueError("run the development-only QEMU test without sudo")
    with open_iso_readonly(iso) as media, tempfile.TemporaryDirectory(
        prefix="lunara-install-reboot-", dir="/tmp",
    ) as directory:
        root = Path(directory)
        disk, reference, variables = root / "install.raw", root / "blank.raw", root / "vars.fd"
        create_sparse_disk(disk)
        create_sparse_disk(reference)
        shutil.copyfile(VARS, variables)
        output.mkdir(parents=True, exist_ok=False)
        live_log = output / "installer-live-serial.log"
        installed_log = output / "installer-installed-serial.log"
        print(f"Booting test-only installer ISO; serial log: {live_log}", flush=True)
        boot(vm_command(disk, variables, iso_fd=media), live_log, live=True,
             timeout=INSTALL_TIMEOUT, pass_fds=(media,))
        check_written_disk(disk, reference)
        print(f"Booting written disk without the ISO; serial log: {installed_log}", flush=True)
        boot(vm_command(disk, variables), installed_log, live=False, timeout=BOOT_TIMEOUT)
        check_written_disk(disk, reference)

    report = {
        "schema": 1,
        "result": "two-boot-test-ok",
        "firmware": "uefi",
        "disk_size_bytes": DISK_BYTES,
        "live_marker": LIVE_OK,
        "installed_marker": INSTALLED_OK,
        "installed_boot_has_iso": False,
    }
    (output / REPORT).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("Development-only fixture installed to a disposable disk and booted without the ISO.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("iso", type=Path, help="instrumented installer write-test ISO, not a release ISO")
    parser.add_argument("output", type=Path, help="new directory for serial logs and result")
    args = parser.parse_args()
    try:
        run(args.iso, args.output)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        parser.exit(1, f"Installer disk-reboot test: {error}\n")


if __name__ == "__main__":
    main()
