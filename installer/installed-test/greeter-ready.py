#!/usr/bin/env python3
"""Relay a fixture-only, focused SDDM greeter event to the host serial log."""
import argparse
import json
import pwd
import subprocess
import sys
import time

import check

EVENT = "LUNARA_FIXTURE_PASSWORD_FIELD_FOCUSED"
READY = "LUNARA_INSTALLED_GREETER_READY"
GREETER_BINARIES = {
    "/usr/bin/sddm-greeter", "/usr/bin/sddm-greeter-qt6",
    "/usr/lib/sddm/sddm-greeter", "/usr/lib/sddm/sddm-greeter-qt6",
}
TIMEOUT = 150


def reports_ready(records, uid):
    for line in records.splitlines():
        try:
            event = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if not isinstance(event, dict):
            continue
        if event.get("_UID") != str(uid) or event.get("_EXE") not in tuple(GREETER_BINARIES):
            continue
        # Qt may place its QML logging category before the message.
        if event.get("MESSAGE") in (EVENT, "qml: " + EVENT):
            return True
    return False


def greeter_events(uid):
    return check.output(
        "/usr/bin/journalctl", "--boot", "--output=json", "--no-pager",
        "--output-fields=MESSAGE,_EXE,_UID", "--lines=16", "--grep=" + EVENT,
        f"_UID={uid}", timeout=5,
    )


def relay():
    check.check_vm()
    check.check_storage()
    check.check_sddm()
    uid = pwd.getpwnam("sddm").pw_uid
    check.require(0 < uid < 1000, "SDDM greeter must use its service account")
    end = time.monotonic() + TIMEOUT
    while time.monotonic() < end:
        try:
            if reports_ready(greeter_events(uid), uid):
                return
        except subprocess.CalledProcessError:
            pass  # journalctl exits nonzero until a matching entry arrives
        time.sleep(1)
    raise check.Refused("no focused installed SDDM greeter was observed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--disposable-installed-test", action="store_true", required=True)
    parser.parse_args()
    try:
        relay()
    except (OSError, KeyError, ValueError, subprocess.SubprocessError) as error:
        print(f"LUNARA_INSTALLED_BOOT_FAILED: {error}", file=sys.stderr, flush=True)
        return 2
    print(READY, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
