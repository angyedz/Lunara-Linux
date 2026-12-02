"""Boot the actual ISO with QEMU and require a guest-generated success marker."""
import os
from pathlib import Path
import selectors
import shutil
import subprocess
import sys
import tempfile
import time


def boot(iso, firmware, variables=None):
    cmd = [
        "qemu-system-x86_64", "-m", "2048", "-smp", "2",
        "-accel", "kvm" if os.access("/dev/kvm", os.R_OK | os.W_OK) else "tcg",
        "-display", "none", "-monitor", "none", "-serial", "stdio",
        "-no-reboot", "-boot", "order=d", "-cdrom", str(iso),
        "-nic", "user,model=virtio-net-pci",
    ]
    if variables is not None:
        cmd += [
            "-drive", "if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd",
            "-drive", f"if=pflash,format=raw,file={variables}",
        ]
    print(f"Testing {firmware}", flush=True)
    log = iso.parent / f"boot-{firmware}.log"
    deadline = time.monotonic() + 600
    selected = passed = False
    tail = b""
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT) as vm, log.open("wb") as out:
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(vm.stdout, selectors.EVENT_READ)
                while time.monotonic() < deadline:
                    if not selector.select(timeout=1):
                        if vm.poll() is not None:
                            break
                        continue
                    data = os.read(vm.stdout.fileno(), 65536)
                    if not data:
                        break
                    out.write(data)
                    out.flush()
                    tail = (tail + data)[-16384:]
                    if not selected and b"Lunara boot smoke test" in tail:
                        vm.stdin.write(b"s")
                        vm.stdin.flush()
                        selected = True
                    if b"LUNARA_SMOKE_FAILED" in tail:
                        raise RuntimeError(f"{firmware} guest checks failed; see {log}")
                    if b"LUNARA_SMOKE_OK" in tail:
                        passed = True
                if not passed or vm.poll() != 0:
                    raise RuntimeError(f"{firmware} boot did not pass; see {log}")
        finally:
            if vm.poll() is None:
                vm.kill()
                vm.wait()
    print(f"{firmware}: live boot passed", flush=True)


def main():
    iso = Path(sys.argv[1]).resolve(strict=True)
    boot(iso, "bios")
    with tempfile.TemporaryDirectory() as work:
        variables = Path(work) / "OVMF_VARS.fd"
        shutil.copyfile("/usr/share/OVMF/OVMF_VARS_4M.fd", variables)
        boot(iso, "uefi", variables)


if __name__ == "__main__":
    main()
