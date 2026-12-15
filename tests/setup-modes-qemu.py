"""Prove the two real Live menu routes without giving either a target disk."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import time

from PIL import Image, ImageOps

TOOLS = Path(__file__).with_name("desktop-preview.py")
SPEC = importlib.util.spec_from_file_location("live_preview_qmp", TOOLS)
QMP = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(QMP)


def eventually(vm, seconds, check, label, interval=0.15):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        if vm.poll() is not None:
            raise RuntimeError(f"VM exited ({vm.returncode}) while waiting for {label}")
        if check():
            return
        time.sleep(interval)
    raise RuntimeError(f"Timed out waiting for {label}")


def key(stream, symbol, hold=55):
    QMP.command(stream, "send-key", {"keys": [{"type": "qcode", "data": symbol}], "hold-time": hold})
    time.sleep(hold / 1000 + 0.045)


def screen_has(stream, output, pattern):
    screen = output / "last-screen.png"
    # This QMP server admits a single connected client. Capture over the
    # already negotiated input channel, never a second QMP handshake.
    screen.unlink(missing_ok=True)
    QMP.command(stream, "screendump", {"filename": str(screen), "format": "png"})
    if not screen.is_file() or screen.stat().st_size == 0:
        raise RuntimeError("QEMU did not produce a framebuffer")
    # OCR is deliberately independent of the guest's exit status and log strings:
    # these words have to be on a real framebuffer.
    with Image.open(screen) as img:
        img = ImageOps.autocontrast(img.convert("L"))
        ratio = max(1.0, min(2.0, 1920 / img.width))
        upscaled = output / "ocr.png"
        img.resize((round(img.width * ratio), round(img.height * ratio))).save(upscaled)
    env = dict(os.environ, OMP_THREAD_LIMIT="1", OMP_NUM_THREADS="1")
    try:
        text = subprocess.run(["tesseract", str(upscaled), "stdout", "--psm", "11"],
                              check=True, capture_output=True, text=True, timeout=15, env=env).stdout
    except subprocess.TimeoutExpired:
        # A dense boot console or a busy runner is not evidence that the route
        # failed. Let the outer deadline retry; the newest raw PNG stays saved.
        (output / "last-screen.txt").write_text("OCR timed out on this frame.\n", encoding="utf-8")
        return False
    (output / "last-screen.txt").write_text(text, encoding="utf-8")
    return pattern.search(" ".join(text.lower().split())) is not None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("iso", type=Path)
    parser.add_argument("mode", choices=["graphical", "tty"])
    parser.add_argument("output", type=Path)
    parser.add_argument("--lunaraboot", action="store_true", help="select the native UEFI menu instead of GRUB")
    args = parser.parse_args()
    iso = args.iso.resolve(strict=True)
    if not iso.is_file():
        parser.error("ISO must be a regular file")
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    firmware = Path("/usr/share/OVMF")
    serial = output / "serial.log"
    vars_path = output / "vars.fd"
    shutil.copyfile(firmware / "OVMF_VARS_4M.fd", vars_path)
    socket_path = output / "qmp.sock"
    accel = "kvm" if os.access("/dev/kvm", os.R_OK | os.W_OK) else "tcg"
    command = [
        "qemu-system-x86_64", "-no-user-config", "-machine", f"q35,accel={accel}",
        "-m", "4096", "-smp", "2", "-vga", "std", "-display", "none",
        "-no-reboot", "-nic", "none", "-monitor", "none",
        "-drive", f"if=pflash,unit=0,format=raw,readonly=on,file={firmware / 'OVMF_CODE_4M.fd'}",
        "-drive", f"if=pflash,unit=1,format=raw,file={vars_path}",
        "-qmp", f"unix:{socket_path},server=on,wait=off", "-serial", f"file:{serial}",
        "-boot", "order=d", "-cdrom", str(iso),
    ]
    with (output / "qemu.log").open("wb") as errors:
        vm = subprocess.Popen(command, stdout=errors, stderr=subprocess.STDOUT)
        try:
            def boot_log():
                return serial.read_bytes() if serial.exists() else b""

            eventually(vm, 20, socket_path.is_socket, "QMP socket")
            with socket.socket(socket.AF_UNIX) as control:
                control.settimeout(20)
                control.connect(str(socket_path))
                with control.makefile("rwb", buffering=0) as stream:
                    if "QMP" not in json.loads(stream.readline()):
                        raise RuntimeError("no QMP greeting")
                    QMP.command(stream, "qmp_capabilities")
                    if args.lunaraboot:
                        eventually(vm, 90, lambda: b"LunaraBoot" in boot_log() and
                                   b"Selecting an entry does not authorize disk changes" in boot_log(),
                                   "real native LunaraBoot menu")
                        key(stream, "1" if args.mode == "graphical" else "2")
                    else:
                        eventually(vm, 90, lambda: b"setup planning" in boot_log() or
                                   b"Calamares, no disk writes" in boot_log(), "real GRUB menu")
                        key(stream, "g" if args.mode == "graphical" else "t")
                    mode_line = re.compile(rb"(?im)(?:kernel )?command line:[^\r\n]*\blunara\.install="
                                           + args.mode.encode() + rb"(?:\s|$)")
                    eventually(vm, 180, lambda: mode_line.search(boot_log()), f"{args.mode} kernel command line")
                    if args.mode == "graphical":
                        # Check branded words in e.g. the title or the welcome text,
                        # not just the presence of a Qt window.
                        pattern = re.compile(r"(?=.*\blunara\b)(?=.*\bpreview\b)(?=.*\bcalamares\b)")
                        eventually(vm, 600, lambda: screen_has(stream, output, pattern),
                                   "visible branded Calamares preview", 4)
                    else:
                        greeting = re.compile(r"lunara live shell")
                        eventually(vm, 600, lambda: screen_has(stream, output, greeting),
                                   "the real Live TTY login greeting", 4)
                        for char in "lunara-install-plan":
                            key(stream, "minus" if char == "-" else char)
                        key(stream, "ret")
                        prompt = re.compile(r"planning only|choose a number")
                        eventually(vm, 35, lambda: screen_has(stream, output, prompt),
                                   "interactive planner prompt", 2)
                        for _ in range(4):
                            key(stream, "1")
                            key(stream, "ret")
                        result = re.compile(r"plan collected only|no installation has taken place")
                        eventually(vm, 35, lambda: screen_has(stream, output, result),
                                   "read-only TTY plan result", 2)
            shutil.copyfile(output / "last-screen.png", output / f"{args.mode}-qemu.png")
            print(f"Verified the actual {args.mode} Live route; no target disk was attached.")
        finally:
            if vm.poll() is None:
                vm.kill()
            vm.wait(timeout=10)
            vars_path.unlink(missing_ok=True)
            socket_path.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
