#!/usr/bin/env python3
"""Verify mapped on-screen X11 dock or foreground application, not just a PID."""
import re
import subprocess
import sys
import time

def call(*args):
    return subprocess.check_output(args, text=True, stderr=subprocess.STDOUT, timeout=5)

def windows():
    return re.findall(r"0x[0-9a-fA-F]+", call("xprop", "-root", "_NET_CLIENT_LIST"))

def dimensions(info):
    return {key: int(value) for key, value in re.findall(
        r"(Absolute upper-left X|Absolute upper-left Y|Width|Height):\s*(-?\d+)", info)}

def valid_window(wid):
    info = call("xwininfo", "-id", wid)
    if "Map State: IsViewable" not in info:
        return None
    d = dimensions(info)
    if len(d) != 4:
        return None
    return d

def probe(mode, pid):
    screen = dimensions(call("xwininfo", "-root"))
    sw, sh = screen["Width"], screen["Height"]
    for wid in windows():
        try:
            props = call("xprop", "-id", wid, "_NET_WM_WINDOW_TYPE", "_NET_WM_PID", "_NET_WM_NAME")
            d = valid_window(wid)
            if not d:
                continue
            x, y = d["Absolute upper-left X"], d["Absolute upper-left Y"]
            w, h = d["Width"], d["Height"]
            if mode == "panel":
                if "_NET_WM_WINDOW_TYPE_DOCK" in props and w >= sw * .5 and 20 <= h <= 120 and y + h >= sh - 24 and y < sh:
                    return wid
            else:
                if not re.search(r"_NET_WM_PID\(CARDINAL\) = " + str(pid) + r"\b", props):
                    continue
                titles = {"settings": "Lunara Settings", "task-manager": "Lunara Task Manager", "update": "Lunara Update"}
                if titles[mode] not in props or w < 400 or h < 300 or x + w <= 0 or y + h <= 0 or x >= sw or y >= sh:
                    continue
                subprocess.run(["wmctrl", "-ia", wid], check=True, timeout=5)
                active = re.findall(r"0x[0-9a-fA-F]+", call("xprop", "-root", "_NET_ACTIVE_WINDOW"))
                if active and int(active[-1], 16) == int(wid, 16):
                    return wid
        except (subprocess.SubprocessError, KeyError, ValueError):
            continue
    return None

if __name__ == "__main__":
    mode = sys.argv[1]
    pid = int(sys.argv[2]) if mode != "panel" else None
    deadline = time.monotonic() + 90
    last = None
    count = 0
    while time.monotonic() < deadline:
        try:
            wid = probe(mode, pid)
        except (subprocess.SubprocessError, KeyError, ValueError):
            wid = None
        count = count + 1 if wid and wid == last else 1 if wid else 0
        last = wid
        if count >= 3:
            print(f"{mode}: verified mapped window {wid}", flush=True)
            sys.exit(0)
        time.sleep(2)
    print(f"{mode}: no suitable visible window", file=sys.stderr)
    sys.exit(1)
