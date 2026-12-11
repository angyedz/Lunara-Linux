"""Boot the special Lunara UEFI fixture with one fresh file-backed test disk."""
import argparse
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile

DISK_BYTES = 16 * 1024**3
MARKER = "LUNARA_INSTALLER_PREFLIGHT_OK "
FAILED = "LUNARA_INSTALLER_PREFLIGHT_FAILED"
CODE = Path("/usr/share/OVMF/OVMF_CODE_4M.fd")
VARS = Path("/usr/share/OVMF/OVMF_VARS_4M.fd")


def commands(iso, disk, variables, accel):
    # JSON blockdev pins both drive formats and treats paths as data. The ISO and
    # built-in firmware are read-only; only these newly created fixtures can change.
    def raw_node(name, path, read_only=False):
        return json.dumps({"node-name": name, "driver": "raw", "read-only": read_only,
                           "file": {"driver": "file", "filename": str(path),
                                    "read-only": read_only}})

    return [
        "qemu-system-x86_64", "-m", "2048", "-smp", "2", "-accel", accel,
        "-display", "none", "-serial", "stdio", "-monitor", "none",
        "-no-reboot", "-nodefaults", "-nic", "none",
        "-smbios", "type=1,product=Lunara Installer CI",
        "-drive", f"if=pflash,format=raw,readonly=on,file={CODE}",
        "-drive", f"if=pflash,format=raw,file={variables}",
        "-blockdev", raw_node("livemedia", iso, read_only=True),
        "-device", "ide-cd,drive=livemedia,bootindex=1",
        "-blockdev", raw_node("installfixture", disk),
        "-device", "virtio-blk-pci,drive=installfixture,serial=lunara-install-ci",
    ]


def parse_report(serial):
    expected = {"schema": 1, "result": "preflight-ok", "target": "/dev/vda",
                "size_bytes": DISK_BYTES, "firmware": "uefi", "writes_performed": False}
    reports = []
    for line in serial.splitlines():
        if FAILED in line:
            raise RuntimeError("guest reported preflight failure")
        if MARKER in line:
            reports.append(json.loads(line.split(MARKER, 1)[1]))
    if (len(reports) != 1 or reports[0] != expected
            or reports[0]["writes_performed"] is not False):
        raise RuntimeError("missing or unexpected guest preflight report")
    return reports[0]


def create_sparse_disk(path):
    with path.open("xb") as file:
        file.truncate(DISK_BYTES)


def run(iso, output):
    if not stat.S_ISREG(iso.lstat().st_mode):
        raise ValueError("the fixture ISO must be an ordinary file")
    output.mkdir(parents=True, exist_ok=True)
    logfile = output / "installer-preflight-serial.log"
    accel = "kvm" if os.access("/dev/kvm", os.R_OK | os.W_OK) else "tcg"
    with tempfile.TemporaryDirectory(prefix="lunara-installer-vm-") as directory:
        root = Path(directory)
        disk, reference, variables = root / "blank.raw", root / "reference.raw", root / "vars.fd"
        create_sparse_disk(disk)
        create_sparse_disk(reference)
        shutil.copyfile(VARS, variables)
        print(f"Booting Lunara installer preflight with {accel}", flush=True)
        try:
            with logfile.open("wb") as stream:
                subprocess.run(commands(iso, disk, variables, accel), stdout=stream,
                               stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                               timeout=540, check=True)
            result = parse_report(logfile.read_text(errors="replace"))
            subprocess.run(["qemu-img", "compare", "-f", "raw", "-F", "raw",
                            str(disk), str(reference)], timeout=90, check=True)
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
            if logfile.exists():
                print(logfile.read_text(errors="replace")[-14000:], file=sys.stderr)
            raise
        (output / "installer-preflight.json").write_text(json.dumps(result, indent=2) + "\n")
        print("Guest preflight passed; test disk contents match the untouched reference.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("iso", type=Path, help="installer-preflight build profile ISO")
    parser.add_argument("output", type=Path, help="log and JSON report directory")
    args = parser.parse_args()
    run(args.iso.absolute(), args.output)


if __name__ == "__main__":
    main()
