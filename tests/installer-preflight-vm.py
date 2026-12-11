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
SPARE_SENTINEL = b"Lunara: leave this unrelated fixture disk untouched"
ADMISSION_OK = "LUNARA_INSTALL_TEST_ADMISSION_OK "
ADMISSION_REFUSED = "LUNARA_INSTALL_TEST_REFUSED:"
INVENTORY_REFUSAL = "expected exactly one whole disk in the disposable VM; lsblk inventory: "
CODE = Path("/usr/share/OVMF/OVMF_CODE_4M.fd")
VARS = Path("/usr/share/OVMF/OVMF_VARS_4M.fd")


def commands(iso, disk, variables, accel, *, spare=None, admission=False):
    # JSON blockdev pins both drive formats and treats paths as data. The ISO and
    # built-in firmware are read-only; only these newly created fixtures can change.
    def raw_node(name, path, read_only=False):
        return json.dumps({"node-name": name, "driver": "raw", "read-only": read_only,
                           "file": {"driver": "file", "filename": str(path),
                                    "read-only": read_only}})

    args = [
        "qemu-system-x86_64", "-m", "2048", "-smp", "2", "-accel", accel,
        "-display", "none", "-serial", "stdio", "-monitor", "none",
        "-no-reboot", "-nodefaults", "-nic", "none",
        "-smbios", "type=1,product=" + ("Lunara CI Install Test" if admission else "Lunara Installer CI"),
        "-drive", f"if=pflash,format=raw,readonly=on,file={CODE}",
        "-drive", f"if=pflash,format=raw,file={variables}",
        "-blockdev", raw_node("livemedia", iso, read_only=True),
        "-device", "ide-cd,drive=livemedia,bootindex=1",
        "-blockdev", raw_node("installfixture", disk),
        "-device", "virtio-blk-pci,drive=installfixture,serial=lunara-install-ci",
    ]
    if spare is not None:
        args += ["-blockdev", raw_node("sparefixture", spare),
                 "-device", "virtio-blk-pci,drive=sparefixture,serial=lunara-unrelated-ci"]
    return args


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


def parse_second_disk_refusal(serial):
    markers = [line.split(FAILED, 1)[1].split()[:1]
               for line in serial.splitlines() if FAILED in line]
    if MARKER in serial or markers != [["status=2"]]:
        raise RuntimeError("guest did not refuse the two-disk fixture")
    inventories = [line.split(INVENTORY_REFUSAL, 1)[1].lstrip()
                   for line in serial.splitlines() if INVENTORY_REFUSAL in line]
    if len(inventories) != 1:
        raise RuntimeError("missing or repeated disk inventory refusal")
    inventory, _ = json.JSONDecoder().raw_decode(inventories[0])
    disks = sorted(item.get("path", "") for item in inventory
                   if isinstance(item, dict) and item.get("type") == "disk")
    if disks != ["/dev/vda", "/dev/vdb"]:
        raise RuntimeError("guest did not see both expected fixture disks")
    return {"schema": 1, "result": "refused-ambiguous-inventory", "disks": disks,
            "writes_performed": False}


def parse_admission(serial, manifest):
    if ADMISSION_REFUSED in serial or MARKER in serial or "LUNARA_INSTALL_TEST_WRITTEN" in serial:
        raise RuntimeError("guest did not run only the admission check")
    reports = [json.JSONDecoder().raw_decode(line.split(ADMISSION_OK, 1)[1].lstrip())[0]
               for line in serial.splitlines() if ADMISSION_OK in line]
    expected = {"schema": 1, "result": "admission-ok", "target": "/dev/vda",
                "size_bytes": DISK_BYTES, "writes_performed": False,
                "payload_sha256": manifest["sha256"], "kernel_version": manifest["kernel_version"]}
    if len(reports) != 1 or reports[0] != expected or reports[0]["writes_performed"] is not False:
        raise RuntimeError("installer admission did not verify the exact payload and disk")
    return reports[0]


def create_sparse_disk(path, sentinel=b""):
    with path.open("xb") as file:
        file.truncate(DISK_BYTES)
        if sentinel:
            file.seek(4 * 1024**2)
            file.write(sentinel)


def run(iso, output, *, second_disk=False, manifest=None):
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
        comparisons = [(disk, reference)]
        spare = None
        if second_disk:
            spare, spare_reference = root / "spare.raw", root / "spare-reference.raw"
            create_sparse_disk(spare, SPARE_SENTINEL)
            create_sparse_disk(spare_reference, SPARE_SENTINEL)
            comparisons.append((spare, spare_reference))
        shutil.copyfile(VARS, variables)
        print(f"Booting Lunara installer preflight with {accel}", flush=True)
        try:
            with logfile.open("wb") as stream:
                subprocess.run(commands(iso, disk, variables, accel, spare=spare,
                                        admission=manifest is not None), stdout=stream,
                               stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                               timeout=540, check=True)
            serial = logfile.read_text(errors="replace")
            if manifest is not None:
                result = parse_admission(serial, manifest)
            else:
                result = parse_second_disk_refusal(serial) if second_disk else parse_report(serial)
            for candidate, original in comparisons:
                subprocess.run(["qemu-img", "compare", "-f", "raw", "-F", "raw",
                                str(candidate), str(original)], timeout=90, check=True)
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
            if logfile.exists():
                serial = logfile.read_text(errors="replace")
                if len(serial) > 18000:
                    serial = serial[:4000] + "\n[... earlier boot output omitted ...]\n" + serial[-14000:]
                print(serial, file=sys.stderr)
            raise
        (output / "installer-preflight.json").write_text(json.dumps(result, indent=2) + "\n")
        if manifest is not None:
            print("Guest admitted the exact offline payload; test disk contents match the untouched reference.")
        elif second_disk:
            print("Guest refused both disks; each matches its untouched reference.")
        else:
            print("Guest preflight passed; test disk contents match the untouched reference.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("iso", type=Path, help="installer-preflight build profile ISO")
    parser.add_argument("output", type=Path, help="log and JSON report directory")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--admission-manifest", type=Path,
                      help="verify the payload admission ISO against its host-side manifest")
    mode.add_argument("--second-disk", action="store_true",
                        help="add a second disposable disk and verify refusal")
    args = parser.parse_args()
    manifest = json.loads(args.admission_manifest.read_text()) if args.admission_manifest else None
    run(args.iso.absolute(), args.output, second_disk=args.second_disk, manifest=manifest)


if __name__ == "__main__":
    main()
