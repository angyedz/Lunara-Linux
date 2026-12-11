"""Verify the genuine Calamares welcome-only window without an install phase."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import re
import secrets
import signal
import stat
import subprocess
import tempfile
import time

CONFIG = Path("/opt/lunara-calamares")
READY_LOG = "STARTUP: Window now visible and ProgressTreeView populated"
TITLE = "Lunara (UI preview only) Installer"
DISPLAY = ":88"


def validate_preview(config):
    settings = json.loads((config / "settings.conf").read_text())
    welcome = json.loads((config / "modules/welcome.conf").read_text())
    branding = json.loads((config / "branding/lunara-preview/branding.desc").read_text())
    if (settings.get("sequence") != [{"show": ["welcome"]}] or "instances" in settings
            or settings.get("modules-search") != ["local"] or settings.get("dont-chroot") is not True):
        raise RuntimeError("UI fixture must contain only the packaged welcome view")
    if welcome.get("requirements") != {"check": [], "required": []}:
        raise RuntimeError("UI fixture must not run disk or network requirement probes")
    if (branding.get("slideshow") != ["lunara.svg"]
            or not (config / "branding/lunara-preview/lunara.svg").is_file()):
        raise RuntimeError("UI fixture requires the local static slideshow asset")
    if (branding.get("navigation") != "none"
            or branding.get("strings", {}).get("productName") != "Lunara (UI preview only)"):
        raise RuntimeError("UI fixture must have no installer navigation and must be clearly labeled")


def window_id(lines):
    for line in lines.splitlines():
        # xwininfo -root -tree emits an ID before the quoted window title.
        match = re.match(r'^\s*(0x[0-9a-f]+)\s+"([^"]+)"', line)
        if match and match.group(2) == TITLE:
            return match.group(1)
    return None


def inspect_isolation(device_dir):
    def scan_error(error):
        raise error

    for parent, directories, files in os.walk(device_dir, followlinks=False, onerror=scan_error):
        for name in (*directories, *files):
            # Also follow an individual node's symlink; spoofed aliases are refused.
            try:
                mode = (Path(parent) / name).stat().st_mode
            except FileNotFoundError:
                continue
            if stat.S_ISBLK(mode):
                raise RuntimeError("UI fixture refuses all block devices")


def stage(message):
    print(f"[calamares-ui] {message}", flush=True)


def stop_child(proc):
    if proc.poll() is not None:
        return
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    try:
        proc.wait(timeout=3)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait(timeout=3)


def start_child(stack, command, env, log):
    with log.open("wb") as stream:
        proc = subprocess.Popen(command, stdout=stream, stderr=subprocess.STDOUT,
                                stdin=subprocess.DEVNULL, env=env, start_new_session=True)
    stack.callback(stop_child, proc)
    return proc


def wait_ready(name, proc, probe, seconds):
    deadline = time.monotonic() + seconds
    while True:
        status = proc.poll()
        if status is not None:
            raise RuntimeError(f"{name} exited before readiness (status {status})")
        if probe():
            stage(f"{name} ready")
            return
        if time.monotonic() >= deadline:
            raise RuntimeError(f"{name} did not become ready in {seconds}s")
        time.sleep(0.25)


def try_read(command, env):
    try:
        result = subprocess.run(command, env=env, stdin=subprocess.DEVNULL,
                                capture_output=True, text=True, timeout=2, check=False)
    except subprocess.TimeoutExpired:
        return None
    return result.stdout if result.returncode == 0 else None


def verify_window(env, log):
    tree = try_read(["/usr/bin/xwininfo", "-root", "-tree"], env)
    wid = window_id(tree or "")
    if wid is None or READY_LOG not in log.read_text(errors="replace"):
        return False
    info = try_read(["/usr/bin/xwininfo", "-id", wid], env)
    return bool(info and "Map State: IsViewable" in info)


def start_preview(work):
    directory = Path(work)
    runtime_dir = directory / "runtime"
    runtime_dir.mkdir(mode=0o700)
    authority = directory / "Xauthority"
    authority.touch(mode=0o600)
    env = dict(os.environ, HOME=work, XDG_RUNTIME_DIR=str(runtime_dir),
               XAUTHORITY=str(authority), DISPLAY=DISPLAY, QT_QPA_PLATFORM="xcb",
               QT_QUICK_BACKEND="software", LANG="C.UTF-8", LC_ALL="C.UTF-8")
    # Never inherit a session bus address or connect to a caller's display.
    env.pop("DBUS_SESSION_BUS_ADDRESS", None)
    logs = {name: directory / f"{name}.log" for name in ("Xvfb", "D-Bus", "Calamares")}
    try:
        with ExitStack() as stack:
            stage("starting isolated Xvfb")
            if try_read(["/usr/bin/xauth", "-f", str(authority), "add", DISPLAY,
                         "MIT-MAGIC-COOKIE-1", secrets.token_hex(16)], env) is None:
                raise RuntimeError("could not initialize local X11 authorization")
            xvfb = start_child(stack, ["/usr/bin/Xvfb", DISPLAY, "-screen", "0", "1280x800x24",
                                      "-nolisten", "tcp", "-auth", str(authority)],
                               env, logs["Xvfb"])
            wait_ready("Xvfb", xvfb, lambda: try_read(["/usr/bin/xdpyinfo"], env) is not None, 12)

            stage("starting isolated D-Bus")
            address = "unix:path=" + str(runtime_dir / "bus")
            bus = start_child(stack, ["/usr/bin/dbus-daemon", "--session", "--nofork", "--nopidfile",
                                      "--address=" + address, "--print-address=1"],
                              env, logs["D-Bus"])
            env["DBUS_SESSION_BUS_ADDRESS"] = address
            bus_probe = ["/usr/bin/dbus-send", "--session", "--print-reply", "--reply-timeout=1000",
                         "--dest=org.freedesktop.DBus", "/org/freedesktop/DBus",
                         "org.freedesktop.DBus.ListNames"]
            wait_ready("D-Bus", bus, lambda: try_read(bus_probe, env) is not None, 12)

            stage("starting Ubuntu Calamares with the Lunara welcome-only config")
            app = start_child(stack, ["/usr/bin/calamares", "-D8", "--config", str(CONFIG)],
                              env, logs["Calamares"])
            wait_ready("Calamares welcome window", app, lambda: verify_window(env, logs["Calamares"]), 40)
    finally:
        for name, log in logs.items():
            if log.is_file():
                stage(f"{name} log (tail)")
                print(log.read_text(errors="replace")[-14000:], flush=True)


def interrupted(signum, _frame):
    stage(f"received signal {signum}, stopping the fixture")
    raise SystemExit(128 + signum)


def main():
    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGINT, interrupted)
    stage("checking preview-only configuration and absence of block devices")
    validate_preview(CONFIG)
    if not (CONFIG / "qml/calamares/slideshow/qmldir").is_file():
        raise RuntimeError("Calamares application config lacks the packaged QML runtime")
    inspect_isolation(Path("/dev"))
    status = subprocess.check_output(
        ["/usr/bin/dpkg-query", "-W", "-f=${db:Status-Status} ${Version}", "calamares"],
        text=True, timeout=5,
    )
    if not status.startswith("installed 3.3."):
        raise RuntimeError(f"unexpected Calamares package status: {status}")
    stage(f"Ubuntu archive Calamares: {status}")

    with tempfile.TemporaryDirectory(prefix="lunara-calamares-ui-") as work:
        start_preview(work)
    print("LUNARA_CALAMARES_UI_OK: welcome window mapped; no installation attempted", flush=True)


if __name__ == "__main__":
    main()
