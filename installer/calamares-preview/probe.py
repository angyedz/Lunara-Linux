"""Verify the genuine Calamares welcome-only window without an install phase."""
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import time

CONFIG = Path("/opt/lunara-calamares")
READY_LOG = "STARTUP: Window now visible and ProgressTreeView populated"
TITLE = "Lunara (UI preview only) Installer"


def validate_preview(config):
    settings = json.loads((config / "settings.conf").read_text())
    welcome = json.loads((config / "modules/welcome.conf").read_text())
    branding = json.loads((config / "branding/lunara-preview/branding.desc").read_text())
    if (settings.get("sequence") != [{"show": ["welcome"]}] or "instances" in settings
            or settings.get("modules-search") != ["local"] or settings.get("dont-chroot") is not True):
        raise RuntimeError("UI fixture must contain only the packaged welcome view")
    if welcome.get("requirements") != {"check": [], "required": []}:
        raise RuntimeError("UI fixture must not run disk or network requirement probes")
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


def main():
    validate_preview(CONFIG)
    inspect_isolation(Path("/dev"))
    status = subprocess.check_output(
        ["/usr/bin/dpkg-query", "-W", "-f=${db:Status-Status} ${Version}", "calamares"],
        text=True,
    )
    if not status.startswith("installed 3.3."):
        raise RuntimeError(f"unexpected Calamares package status: {status}")
    print(f"Ubuntu archive Calamares: {status}", flush=True)

    with tempfile.TemporaryDirectory(prefix="lunara-calamares-ui-") as work:
        directory = Path(work)
        log = directory / "calamares.log"
        runtime_dir = directory / "runtime"
        runtime_dir.mkdir(mode=0o700)
        env = dict(os.environ, HOME=work, XDG_RUNTIME_DIR=str(runtime_dir), QT_QPA_PLATFORM="xcb",
                   QT_QUICK_BACKEND="software", LANG="C.UTF-8", LC_ALL="C.UTF-8")
        with log.open("wb") as stream:
            proc = subprocess.Popen(
                ["/usr/bin/calamares", "-D8", "--config", str(CONFIG)],
                stdout=stream, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env,
            )
            try:
                deadline = time.monotonic() + 40
                while time.monotonic() < deadline and proc.poll() is None:
                    tree = subprocess.check_output(
                        ["/usr/bin/xwininfo", "-root", "-tree"], text=True, timeout=5, env=env,
                    )
                    wid = window_id(tree)
                    if wid and READY_LOG in log.read_text(errors="replace"):
                        info = subprocess.check_output(
                            ["/usr/bin/xwininfo", "-id", wid], text=True, timeout=5, env=env,
                        )
                        if "Map State: IsViewable" in info:
                            print("LUNARA_CALAMARES_UI_OK: welcome window mapped; no installation attempted")
                            return
                    time.sleep(0.25)
                raise RuntimeError("the Lunara Calamares welcome window did not finish loading")
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(timeout=5)
                print(log.read_text(errors="replace")[-18000:])


if __name__ == "__main__":
    main()
