"""Boot the actual live ISO and require a successful guest check and shutdown."""
import argparse
import os
from pathlib import Path
import selectors
import shutil
import subprocess
import sys
import tempfile
import time


def boot(iso, firmware, variables=None):
    accel = "kvm" if os.access("/dev/kvm", os.R_OK | os.W_OK) else "tcg"
    cmd = [
        "qemu-system-x86_64", "-m", "2048", "-smp", "2",
        "-accel", accel, "-display", "none", "-monitor", "none",
        "-serial", "stdio", "-no-reboot", "-boot", "order=d",
        "-cdrom", str(iso), "-nic", "user,model=virtio-net-pci",
    ]
    if variables is not None:
        cmd += [
            "-drive", "if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd",
            "-drive", f"if=pflash,format=raw,file={variables}",
        ]

    log = iso.parent / f"boot-{firmware}.log"
    deadline = time.monotonic() + 480
    heartbeat = time.monotonic() + 30
    selected = passed = False
    tail = b""
    print(f"Testing {firmware} with {accel}; log: {log}", flush=True)

    # Open the log before launching QEMU: a permission error must never
    # leave a VM running while Popen.__exit__ waits for it.
    with log.open("wb") as out:
        vm = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, bufsize=0)
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(vm.stdout, selectors.EVENT_READ)
                while time.monotonic() < deadline:
                    if time.monotonic() >= heartbeat:
                        print(f"\n{firmware}: waiting (menu selected={selected}, guest passed={passed})",
                              flush=True)
                        heartbeat = time.monotonic() + 30
                    if not selector.select(timeout=1):
                        if vm.poll() is not None:
                            break
                        continue
                    data = os.read(vm.stdout.fileno(), 65536)
                    if not data:
                        break
                    out.write(data)
                    out.flush()
                    sys.stdout.buffer.write(data)
                    sys.stdout.buffer.flush()
                    tail = (tail + data)[-16384:]
                    if not selected and b"Lunara boot smoke test" in tail:
                        vm.stdin.write(b"s")
                        vm.stdin.flush()
                        selected = True
                        print("\nSelected diagnostic GRUB entry", flush=True)
                    if b"LUNARA_SMOKE_FAILED" in tail:
                        raise RuntimeError(f"{firmware}: guest checks failed; see {log}")
                    if b"LUNARA_SMOKE_OK" in tail:
                        passed = True

            if not passed:
                raise RuntimeError(f"{firmware}: no guest success marker; see {log}")
            remaining = max(0.1, deadline - time.monotonic())
            if vm.wait(timeout=min(remaining, 15)) != 0:
                raise RuntimeError(f"{firmware}: abnormal QEMU exit; see {log}")
        finally:
            if vm.poll() is None:
                vm.kill()
                vm.wait(timeout=10)
            vm.stdin.close()
            vm.stdout.close()
    print(f"{firmware}: live boot passed", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("iso", type=Path)
    parser.add_argument("firmware", choices=("bios", "uefi", "both"),
                        nargs="?", default="both")
    args = parser.parse_args()
    iso = args.iso.resolve(strict=True)
    if args.firmware in ("bios", "both"):
        boot(iso, "bios")
    if args.firmware in ("uefi", "both"):
        with tempfile.TemporaryDirectory() as work:
            variables = Path(work) / "OVMF_VARS.fd"
            shutil.copyfile("/usr/share/OVMF/OVMF_VARS_4M.fd", variables)
            boot(iso, "uefi", variables)


if __name__ == "__main__":
    main()
