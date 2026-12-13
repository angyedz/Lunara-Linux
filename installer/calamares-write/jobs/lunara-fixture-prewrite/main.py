"""Recheck current fixture admission after Calamares' final UI confirmation."""

import json
import re
import subprocess

import libcalamares

GATE = "/usr/lib/lunara/lunara-installer-write-gate.py"
MARKER = "LUNARA_INSTALL_TEST_ADMISSION_OK "
SIZE = 16 * 1024**3
USER = "lunara-install"
MAX_REPORT = 8192


class Refused(ValueError):
    pass


def recheck_admission():
    gate = subprocess.run(
        ["/usr/bin/python3", GATE, "--disposable-install-test", "--check-only"],
        stdin=subprocess.DEVNULL, capture_output=True, check=True, text=True, timeout=150,
    )
    text = gate.stdout
    if len(text) > MAX_REPORT or text.count("\n") != 1 or not text.startswith(MARKER):
        raise Refused("guest admission did not provide its exact report")
    report = json.loads(text.removeprefix(MARKER))
    if not isinstance(report, dict) or set(report) != {
        "schema", "result", "target", "size_bytes", "writes_performed",
        "kernel_version", "payload_sha256",
    }:
        raise Refused("guest admission returned unexpected fields")
    if (type(report["schema"]) is not int or report["schema"] != 1
            or report["result"] != "admission-ok" or report["target"] != "/dev/vda"
            or type(report["size_bytes"]) is not int or report["size_bytes"] != SIZE
            or report["writes_performed"] is not False
            or not isinstance(report["kernel_version"], str)
            or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.+~_-]{0,127}", report["kernel_version"])
            or not isinstance(report["payload_sha256"], str)
            or not re.fullmatch(r"[a-f0-9]{64}", report["payload_sha256"])):
        raise Refused("guest admission does not match the exact blank-disk fixture")
    return report


def pretty_name():
    return "Recheck the disposable Lunara fixture"


def run():
    try:
        # Calamares Users writes these exact keys while updating the UI.
        if libcalamares.globalstorage.value("username") != USER:
            raise Refused("choose the prescribed regular fixture account")
        if libcalamares.globalstorage.value("autoLoginUser") not in (None, ""):
            raise Refused("autologin is not allowed in the installed login test")
        recheck_admission()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        return ("Lunara write fixture refused", str(error))

    # Intentionally fail closed even after admission. The current profile does
    # not enqueue any native write job; the separate slice that connects the
    # target-root validation and the installed probe must explicitly unlock it.
    return ("Lunara write fixture is not enabled",
            "The blank disk and staged payload passed admission. No installation was run.")
