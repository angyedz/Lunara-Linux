"""Capture the actual QEMU framebuffer after the guest's X11 desktop is ready."""
from contextlib import ExitStack
from io import BytesIO
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from PIL import Image, ImageChops, ImageOps

import desktop_benchmark as benchmark


def command(stream, name, arguments=None):
    request = {"execute": name}
    if arguments:
        request["arguments"] = arguments
    stream.write(json.dumps(request).encode() + b"\n")
    while True:
        line = stream.readline()
        if not line:
            raise RuntimeError("QMP disconnected")
        reply = json.loads(line)
        if "error" in reply:
            raise RuntimeError(reply["error"])
        if "return" in reply:
            return reply["return"]


def connect_preview_control(path, timeout=15):
    """Connect before the guest reads virtio; a disconnected host yields EOF."""
    deadline = time.monotonic() + timeout
    while True:
        channel = socket.socket(socket.AF_UNIX)
        channel.settimeout(10)
        try:
            channel.connect(str(path))
            return channel
        except (FileNotFoundError, ConnectionRefusedError) as error:
            channel.close()
            if time.monotonic() >= deadline:
                raise RuntimeError("QEMU preview control socket never opened") from error
            time.sleep(0.1)
        except BaseException:
            channel.close()
            raise


def capture(qmp, destination):
    with socket.socket(socket.AF_UNIX) as connection:
        connection.settimeout(15)
        connection.connect(str(qmp))
        with connection.makefile("rwb", buffering=0) as stream:
            greeting = json.loads(stream.readline())
            if "QMP" not in greeting:
                raise RuntimeError("Expected QMP greeting")
            command(stream, "qmp_capabilities")
            command(stream, "screendump", {"filename": str(destination), "format": "png"})
    if not destination.is_file() or destination.stat().st_size == 0:
        raise RuntimeError("QEMU did not produce an image")


def send_shortcut(qmp, *keys):
    with socket.socket(socket.AF_UNIX) as connection:
        connection.settimeout(10)
        connection.connect(str(qmp))
        with connection.makefile("rwb", buffering=0) as stream:
            if "QMP" not in json.loads(stream.readline()):
                raise RuntimeError("Expected QMP greeting for keyboard input")
            command(stream, "qmp_capabilities")
            command(stream, "send-key", {
                "keys": [{"type": "qcode", "data": key} for key in keys], "hold-time": 85,
            })
    time.sleep(.2)


def capture_menu(qmp, destination, words, required):
    # A mapped app or sent shortcut is insufficient. Verify unique words on
    # the real guest framebuffer; ordinary Settings lacks these command sets.
    env = dict(os.environ, OMP_THREAD_LIMIT="1", OMP_NUM_THREADS="1")
    deadline = time.monotonic() + 24
    while time.monotonic() < deadline:
        capture(qmp, destination)
        try:
            text = subprocess.run(["tesseract", str(destination), "stdout", "--psm", "11"],
                                  check=True, capture_output=True, text=True, timeout=8, env=env).stdout
        except subprocess.TimeoutExpired:
            continue
        if sum(word in " ".join(text.lower().split()) for word in words) >= required:
            return
        time.sleep(.5)
    raise RuntimeError(f"No visible menu verified in {destination.name}")


def read_search_field(frame):
    # This preview pins the Settings geometry and uses the dark palette.
    # OCR the entire text area (not the icon or border) so extra words fail.
    with Image.open(frame) as image:
        if image.size != (1280, 800):
            raise RuntimeError(f"Unexpected Settings framebuffer size: {image.size}")
        field = image.crop((155, 108, 322, 131)).convert("L")
    field = ImageOps.autocontrast(ImageOps.invert(field))
    field = field.resize((field.width * 4, field.height * 4), Image.Resampling.LANCZOS)
    field = ImageOps.expand(field, border=20, fill=255)
    env = dict(os.environ, OMP_THREAD_LIMIT="1", OMP_NUM_THREADS="1")
    text = subprocess.run(
        ["tesseract", "stdin", "stdout", "--psm", "7", "-l", "eng"],
        input=png_bytes(field), check=True, capture_output=True, timeout=8, env=env,
    ).stdout.decode("utf-8").strip()
    # The blinking caret sometimes appears as a final vertical bar.
    return text.removesuffix("|").rstrip()


def png_bytes(image):
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def capture_pasted_search(qmp, destination):
    deadline = time.monotonic() + 24
    last = ""
    while time.monotonic() < deadline:
        capture(qmp, destination)
        try:
            last = read_search_field(destination)
        except subprocess.TimeoutExpired:
            continue
        if last == "appapp":
            return
        time.sleep(.5)
    raise RuntimeError(f"Settings Paste did not show 'appapp'; last OCR result: {last!r}")


def menu_word_position(image, word):
    env = dict(os.environ, OMP_THREAD_LIMIT="1", OMP_NUM_THREADS="1")
    tsv = subprocess.run(
        ["tesseract", str(image), "stdout", "--psm", "11", "tsv"],
        check=True, capture_output=True, text=True, timeout=8, env=env).stdout
    matches = []
    for line in tsv.splitlines():
        fields = line.split("\t")
        if len(fields) == 12 and fields[0] == "5" and fields[11].casefold() == word.casefold():
            x, y, w, h = map(int, fields[6:10])
            matches.append((x + w // 2, y + h // 2))
    if len(matches) != 1:
        raise RuntimeError(f"Expected one visible matching command {word!r}, found {len(matches)}")
    return matches[0]


def activate_visible_menu_word(qmp, image, word):
    x, y = menu_word_position(image, word)
    with Image.open(image) as framebuffer:
        width, height = framebuffer.size
    events = [{"type": "abs", "data": {"axis": axis, "value": pos * 32767 // (size - 1)}}
              for axis, pos, size in (("x", x, width), ("y", y, height))]
    mouse = lambda down: {"type": "btn", "data": {"button": "left", "down": down}}
    with socket.socket(socket.AF_UNIX) as connection:
        connection.settimeout(10)
        connection.connect(str(qmp))
        with connection.makefile("rwb", buffering=0) as stream:
            if "QMP" not in json.loads(stream.readline()):
                raise RuntimeError("Expected QMP greeting for pointer input")
            command(stream, "qmp_capabilities")
            command(stream, "input-send-event", {"events": events + [mouse(True)]})
            command(stream, "input-send-event", {"events": [mouse(False)]})


def assert_visible_changes(desktop, settings):
    with Image.open(desktop) as a, Image.open(settings) as b:
        a, b = a.convert("RGB"), b.convert("RGB")
        if a.size != b.size:
            raise RuntimeError("Desktop and Settings dimensions differ")
        diff = ImageChops.difference(a, b)
        # Ignore cursor movements and minor animation noise. A real application
        # window should change a significant area of the framebuffer.
        changed = sum(1 for pixel in diff.getdata() if max(pixel) >= 20)
        ratio = changed / (a.width * a.height)
        print(f"Settings changed {ratio:.1%} of desktop pixels", flush=True)
        if ratio < 0.05:
            raise RuntimeError("Settings is not visibly rendered: screenshot difference below 5%")

def panel_is_rendered(desktop, wallpaper):
    with Image.open(desktop) as a, Image.open(wallpaper) as b:
        a, b = a.convert("RGB"), b.convert("RGB")
        # Plasma wallpaper may be stretched, cropped or fit; compare the bottom
        # strip against all common scaling modes to reject wallpaper-only frames.
        from PIL import ImageOps
        candidates = [b.resize(a.size), ImageOps.fit(b, a.size), ImageOps.pad(b, a.size)]
        box = (0, a.height - max(24, int(a.height * .04)), a.width, a.height)
        strip = a.crop(box)
        # A visible dock should have a nontrivial amount of changed pixels
        # including the app icons. Window mapping is also checked in the guest.
        ratios = []
        for image in candidates:
            diff = ImageChops.difference(strip, image.crop(box))
            ratios.append(sum(1 for p in diff.getdata() if max(p) >= 25) / (strip.width * strip.height))
        print(f"Panel strip differs from wallpaper by at least {min(ratios):.1%}", flush=True)
        return min(ratios) >= 0.035

def main():
    iso = Path(sys.argv[1]).resolve(strict=True)
    output = Path(sys.argv[2]).resolve()
    output.mkdir(parents=True, exist_ok=True)
    log = output / "serial.log"
    accel = "kvm" if os.access("/dev/kvm", os.R_OK | os.W_OK) else "tcg"
    with tempfile.TemporaryDirectory() as work:
        qmp = Path(work) / "qmp.sock"
        control = Path(work) / "control.sock"
        cmd = [
            "qemu-system-x86_64", "-m", str(benchmark.MEMORY_MIB), "-smp", str(benchmark.CPUS),
            "-accel", accel, "-display", "none", "-vga", "std",
            "-smbios", "type=1,product=Lunara CI Preview",
            "-serial", f"file:{log}", "-monitor", "none",
            "-qmp", f"unix:{qmp},server=on,wait=off",
            "-chardev", f"socket,id=preview,path={control},server=on,wait=off",
            "-device", "virtio-serial-pci",
            "-device", "usb-tablet", "-usb",
            "-device", "virtserialport,chardev=preview,name=org.lunara.preview",
            "-no-reboot", "-boot", "order=d", "-cdrom", str(iso),
            "-nic", "user,model=virtio-net-pci",
        ]
        print(f"Booting actual desktop ISO with {accel}", flush=True)
        with ExitStack() as stack, (output / "qemu.log").open("wb") as errors:
            started_ns = time.monotonic_ns()
            vm = subprocess.Popen(cmd, stdout=errors, stderr=subprocess.STDOUT)
            try:
                channel = stack.enter_context(connect_preview_control(control))
                deadline = time.monotonic() + 720
                desktop_captured = False
                panel_attempt_deadline = None
                while time.monotonic() < deadline:
                    if vm.poll() is not None:
                        raise RuntimeError(f"QEMU exited early: {vm.returncode}")
                    serial = log.read_bytes() if log.exists() else b""
                    if b"LUNARA_DESKTOP_FAILED" in serial:
                        phase = "opening Settings" if desktop_captured else "preparing the desktop"
                        raise RuntimeError(f"Guest preview failed while {phase}; see serial.log")
                    if not desktop_captured and b"LUNARA_DESKTOP_READY" in serial:
                        if b"LUNARA_APPEARANCE_PORTAL_OK dark-light-dark" not in serial:
                            raise RuntimeError("Guest did not verify both Settings portal/GTK transitions")
                        print("Verified GTK and Settings portal dark/light transitions in the guest", flush=True)
                        if panel_attempt_deadline is None:
                            panel_attempt_deadline = time.monotonic() + 40
                        capture(qmp, output / "desktop.png")
                        desktop_captured = panel_is_rendered(
                            output / "desktop.png", Path("build/branding/wallpaper.png"))
                        timeout = time.monotonic() >= panel_attempt_deadline
                        if not desktop_captured and (timeout or b"LUNARA_SETTINGS_READY" in serial):
                            raise RuntimeError("Plasma panel did not paint before the capture deadline")
                        if desktop_captured:
                            desktop_ns = time.monotonic_ns()
                            print("Captured live KDE X11 desktop framebuffer", flush=True)
                            channel.sendall(b"desktop-captured\n")
                    if desktop_captured and b"LUNARA_SETTINGS_READY" in serial:
                        capture(qmp, output / "settings.png")
                        assert_visible_changes(output / "desktop.png", output / "settings.png")
                        done_ns = time.monotonic_ns()
                        benchmark.record(
                            iso, output / "desktop-benchmark.json", accel, serial,
                            ready_ms=(desktop_ns - started_ns) // 1_000_000,
                            settings_ms=(done_ns - desktop_ns) // 1_000_000,
                            source_commit=os.environ.get("GITHUB_SHA"),
                        )
                        print("Captured live Lunara Settings inside QEMU", flush=True)
                        if os.environ.get("LUNARA_CAPTURE_WINDOW_MENUS") == "1":
                            # KWin's Window Operations shortcut is Alt+F3.
                            # Alt+Space instead opens Plasma's KRunner.
                            send_shortcut(qmp, "alt", "f3")
                            capture_menu(qmp, output / "window-menu.png",
                                         ("minimize", "maximize", "resize", "close"), 3)
                            send_shortcut(qmp, "esc")
                            send_shortcut(qmp, "ctrl", "f")
                            # A real selection and clipboard make the edit
                            # commands legible and exercise their enabled state.
                            for key in ("a", "p", "p"):
                                send_shortcut(qmp, key)
                            send_shortcut(qmp, "ctrl", "a")
                            send_shortcut(qmp, "ctrl", "c")
                            send_shortcut(qmp, "shift", "f10")
                            capture_menu(qmp, output / "edit-menu.png",
                                         ("copy", "paste", "select all"), 3)
                            # Move the insertion point past the initial word, then
                            # invoke Paste through its visible menu command (not
                            # a shortcut). The typed field must contain both copies.
                            send_shortcut(qmp, "esc")
                            send_shortcut(qmp, "end")
                            send_shortcut(qmp, "shift", "f10")
                            capture_menu(qmp, output / "paste-menu.png", ("paste", "select all"), 2)
                            activate_visible_menu_word(qmp, output / "paste-menu.png", "Paste")
                            capture_pasted_search(qmp, output / "paste-result.png")
                            print("Verified KWin menu and clicked Settings Paste command", flush=True)
                        return
                    time.sleep(2)
                raise RuntimeError("Desktop readiness timed out")
            except Exception:
                if qmp.exists() and vm.poll() is None:
                    try:
                        capture(qmp, output / "diagnostic.png")
                    except Exception as error:
                        print(f"Diagnostic capture failed: {error}", file=sys.stderr)
                if log.exists():
                    serial_text = log.read_text(errors="replace")
                    for line in serial_text.splitlines():
                        if "LUNARA_" in line:
                            print(line, file=sys.stderr)
                    print(serial_text[-16000:], file=sys.stderr)
                raise
            finally:
                if vm.poll() is None:
                    vm.kill()
                vm.wait(timeout=10)


if __name__ == "__main__":
    main()
