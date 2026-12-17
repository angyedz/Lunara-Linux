"""Development-only two-boot test for a specially instrumented Lunara installer ISO."""

import argparse
import contextlib
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import selectors
import shutil
import socket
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
GREETER_READY = "LUNARA_INSTALLED_GREETER_READY"
# Disposable fixture only. Do not accept arguments or read real credentials.
FIXTURE_PASSWORD = "lunaraci2026"
QMP_TIMEOUT = 15
QMP_FRAME_LIMIT = 65536
KEY_HOLD_MS = 70
KEY_GAP = 0.12
REFUSALS = ("LUNARA_INSTALL_TEST_REFUSED", "LUNARA_INSTALL_TEST_FAILED",
            "LUNARA_INSTALLED_BOOT_FAILED")
SERIAL_LIMIT = 8 * 1024**2
INSTALL_TIMEOUT = 1200
BOOT_TIMEOUT = 480
REPORT = "installer-reboot.json"
STAGES = "installer-reboot-stages.jsonl"


def raw_node(name, path, read_only=False):
    return json.dumps({
        "node-name": name,
        "driver": "raw",
        "read-only": read_only,
        "file": {"driver": "file", "filename": str(path), "read-only": read_only},
    })


def vm_command(disk, variables, *, iso_fd=None, greeter_qmp=None):
    if iso_fd is not None and greeter_qmp is not None:
        raise ValueError("the live installer must not have a greeter QMP socket")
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
    if greeter_qmp is not None:
        command += ["-qmp", f"unix:{greeter_qmp},server=on,wait=off"]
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



def verify_iso(media, expected_sha256):
    if re.fullmatch(r"[a-fA-F0-9]{64}", expected_sha256) is None:
        raise ValueError("the expected installer ISO SHA-256 must be 64 hex digits")
    before = os.fstat(media)
    digest = hashlib.sha256()
    offset = 0
    while offset < before.st_size:
        block = os.pread(media, min(1024**2, before.st_size - offset), offset)
        if not block:
            raise RuntimeError("installer ISO became shorter during verification")
        digest.update(block)
        offset += len(block)
    after = os.fstat(media)
    if (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
        after.st_size, after.st_mtime_ns, after.st_ctime_ns
    ):
        raise RuntimeError("installer ISO changed during verification")
    measured = digest.hexdigest()
    if not hmac.compare_digest(measured, expected_sha256.lower()):
        raise RuntimeError("installer ISO SHA-256 mismatch before QEMU launch")
    return measured, offset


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


class QMP:
    def __init__(self, channel, deadline):
        self.channel = channel
        self.deadline = deadline
        self.pending = bytearray()
        self.id = 0

    def remaining(self):
        delay = self.deadline - time.monotonic()
        if delay <= 0:
            raise TimeoutError("timed out driving the disposable SDDM greeter")
        return delay

    def read(self):
        while b"\n" not in self.pending:
            self.channel.settimeout(self.remaining())
            block = self.channel.recv(4096)
            if not block:
                raise RuntimeError("greeter QMP disconnected")
            self.pending.extend(block)
            if len(self.pending) > QMP_FRAME_LIMIT:
                raise RuntimeError("greeter QMP response exceeded size limit")
        raw, _, self.pending = self.pending.partition(b"\n")
        response = json.loads(raw)
        if not isinstance(response, dict):
            raise RuntimeError("invalid greeter QMP response")
        return response

    def invoke(self, name, arguments=None):
        self.id += 1
        query = {"execute": name, "id": self.id}
        if arguments is not None:
            query["arguments"] = arguments
        self.channel.settimeout(self.remaining())
        self.channel.sendall(json.dumps(query).encode("ascii") + b"\n")
        for _ in range(32):
            reply = self.read()
            if "event" in reply:
                continue
            if reply.get("id") != self.id or "error" in reply or "return" not in reply:
                raise RuntimeError(f"greeter QMP rejected or mismatched {name}")
            return reply["return"]
        raise RuntimeError("too many asynchronous greeter QMP messages")


def submit_fixture_login(qmp_path, boot_deadline):
    deadline = min(boot_deadline, time.monotonic() + QMP_TIMEOUT)
    with socket.socket(socket.AF_UNIX) as channel:
        qmp = QMP(channel, deadline)
        channel.settimeout(qmp.remaining())
        channel.connect(str(qmp_path))
        if not isinstance(qmp.read().get("QMP"), dict):
            raise RuntimeError("missing greeter QMP greeting")
        qmp.invoke("qmp_capabilities")
        status = qmp.invoke("query-status")
        if not isinstance(status, dict) or status.get("running") is not True:
            raise RuntimeError("cannot type into a stopped greeter")
        for key in (*FIXTURE_PASSWORD, "ret"):
            # No credentials on serial, arguments, or log output. The guest
            # READY marker promises the sole fixture account is preselected and
            # its ordinary password field has focus.
            qmp.invoke("send-key", {
                "keys": [{"type": "qcode", "data": key}], "hold-time": KEY_HOLD_MS,
            })
            if key != "ret":
                time.sleep(min(KEY_GAP, qmp.remaining()))


class GreeterHandshake:
    """Recognize exact serial lines, including a marker split across reads."""

    def __init__(self, path, deadline):
        self.path = path
        self.deadline = deadline
        self.pending = b""
        self.submitted = False

    def feed(self, data):
        lines = (self.pending + data).split(b"\n")
        self.pending = lines.pop()
        tokens = [line.strip() for line in lines]
        if any(token.encode("ascii") in line for token in REFUSALS for line in tokens):
            raise RuntimeError("guest reported installer refusal or failure")
        if LIVE_OK.encode("ascii") in tokens:
            raise RuntimeError("live installer marker appeared on the disk-only boot")
        ready = tokens.count(GREETER_READY.encode("ascii"))
        accepted = INSTALLED_OK.encode("ascii") in tokens
        if accepted and not self.submitted:
            raise RuntimeError("installed acceptance arrived before explicit greeter input")
        if not ready:
            return
        if ready != 1 or self.submitted:
            raise RuntimeError("duplicate installed greeter readiness")
        submit_fixture_login(self.path, self.deadline)
        self.submitted = True


def boot(command, logfile, *, live, timeout, pass_fds=(), greeter_qmp=None):
    if live and greeter_qmp is not None:
        raise ValueError("cannot send greeter input in the live installer")
    deadline = time.monotonic() + timeout
    greeter = GreeterHandshake(greeter_qmp, deadline) if greeter_qmp is not None else None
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
                    if greeter is not None:
                        greeter.feed(data)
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
    if greeter is not None and not greeter.submitted:
        raise RuntimeError("no explicit installed SDDM greeter input was submitted")
    require_marker(logfile.read_text(encoding="utf-8", errors="replace"), live=live)


def record_stage(directory, stage, **details):
    """Preserve completed milestones even when a later boot fails."""
    row = {"schema": 1, "stage": stage, **details}
    with (directory / STAGES).open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(row, sort_keys=True) + "\n")


def run(iso, output, expected_sha256):
    if os.geteuid() == 0:
        raise ValueError("run the development-only QEMU test without sudo")
    with open_iso_readonly(iso) as media, tempfile.TemporaryDirectory(
        prefix="lunara-install-reboot-", dir="/tmp",
    ) as directory:
        sha256, size = verify_iso(media, expected_sha256)
        print(f"Installer ISO verified before QEMU: sha256={sha256} bytes={size}", flush=True)
        root = Path(directory)
        disk, reference, variables = root / "install.raw", root / "blank.raw", root / "vars.fd"
        create_sparse_disk(disk)
        create_sparse_disk(reference)
        shutil.copyfile(VARS, variables)
        output.mkdir(parents=True, exist_ok=False)
        record_stage(output, "iso-digest-verified", iso_sha256=sha256, iso_size_bytes=size)
        live_log = output / "installer-live-serial.log"
        installed_log = output / "installer-installed-serial.log"
        print(f"Booting test-only installer ISO; serial log: {live_log}", flush=True)
        boot(vm_command(disk, variables, iso_fd=media), live_log, live=True,
             timeout=INSTALL_TIMEOUT, pass_fds=(media,))
        check_written_disk(disk, reference)
        record_stage(output, "live-write-verified", guest_marker=LIVE_OK, disk_changed=True)
        print(f"Booting written disk without the ISO; serial log: {installed_log}", flush=True)
        qmp = root / "greeter.sock"
        command = vm_command(disk, variables, greeter_qmp=qmp)
        record_stage(output, "disk-only-boot-requested", iso_attached=False,
                     firmware_variables="reused-from-install")
        boot(command, installed_log, live=False,
             timeout=BOOT_TIMEOUT, greeter_qmp=qmp)
        check_written_disk(disk, reference)
        record_stage(output, "installed-login-verified", guest_marker=INSTALLED_OK,
                     greeter_marker=GREETER_READY, bootloader_identity_verified=False)

    report = {
        "schema": 2,
        "iso_sha256": sha256,
        "iso_size_bytes": size,
        "result": "two-boot-test-ok",
        "firmware": "uefi",
        "disk_size_bytes": DISK_BYTES,
        "live_marker": LIVE_OK,
        "installed_marker": INSTALLED_OK,
        "installed_boot_has_iso": False,
        "installed_greeter_marker": GREETER_READY,
        "installed_login_input": "fixture-password-over-private-qmp",
    }
    (output / REPORT).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("Development-only fixture installed to a disposable disk and booted without the ISO.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("iso", type=Path, help="instrumented installer write-test ISO, not a release ISO")
    parser.add_argument("output", type=Path, help="new directory for serial logs and result")
    parser.add_argument("--expected-sha256", required=True,
                        help="digest from the verified installer fixture build")
    args = parser.parse_args()
    try:
        run(args.iso, args.output, args.expected_sha256)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        parser.exit(1, f"Installer disk-reboot test: {error}\n")


if __name__ == "__main__":
    main()
