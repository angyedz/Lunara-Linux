"""Record and compare bounded single-boot Desktop Live preview measurements."""

import argparse
import json
from pathlib import Path
import re
import sys

ARCH = "amd64"
MEMORY_MIB = 4096
CPUS = 2
PROFILE = "desktop-live-x11"
LIMIT = 8192
MEASUREMENTS = ("iso_bytes", "guest_ram_used_kib", "desktop_ready_ms", "settings_after_desktop_ms")
IDENTITY = ("schema", "profile", "architecture", "accel", "vm_memory_mib", "vm_cpus")


def memory_from_serial(serial):
    records = re.findall(
        # systemd's journal+console forwards script stdout with a kernel timestamp and syslog prefix.
        rb"^(?:\[ *[0-9]{1,9}\.[0-9]{6}\] report-desktop-ready\[[0-9]{1,10}\]: )?"
        rb"LUNARA_PREVIEW_MEMORY total_kib=([0-9]{1,9}) available_kib=([0-9]{1,9})\r?$",
        serial, re.MULTILINE,
    )
    if len(records) != 1:
        raise ValueError("expected exactly one guest-memory measurement")
    total, available = map(int, records[0])
    if not 0 < available <= total <= MEMORY_MIB * 1024:
        raise ValueError("guest-memory measurement is outside the configured VM range")
    return total, total - available


def record(iso, output, accel, serial, *, ready_ms, settings_ms, source_commit=None):
    total, used = memory_from_serial(serial)
    report = {
        "schema": 1, "profile": PROFILE, "architecture": ARCH, "accel": accel,
        "vm_memory_mib": MEMORY_MIB, "vm_cpus": CPUS, "source_commit": source_commit,
        "iso_bytes": iso.stat().st_size, "guest_ram_total_kib": total,
        "guest_ram_used_kib": used, "desktop_ready_ms": ready_ms,
        "settings_after_desktop_ms": settings_ms,
    }
    validate(report)
    with output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, sort_keys=True, indent=2)
        stream.write("\n")


def validate(report):
    expected = {*IDENTITY, *MEASUREMENTS, "guest_ram_total_kib", "source_commit"}
    if not isinstance(report, dict) or set(report) != expected:
        raise ValueError("unexpected Desktop benchmark fields")
    if (type(report["schema"]) is not int or report["schema"] != 1
            or report["profile"] != PROFILE or report["architecture"] != ARCH
            or report["accel"] not in ("tcg", "kvm")
            or type(report["vm_cpus"]) is not int or not 1 <= report["vm_cpus"] <= 32
            or type(report["vm_memory_mib"]) is not int or not 1024 <= report["vm_memory_mib"] <= 65536):
        raise ValueError("invalid Desktop benchmark VM configuration")
    for field in (*MEASUREMENTS, "guest_ram_total_kib"):
        if type(report[field]) is not int or not 0 < report[field] <= 16 * 1024**3:
            raise ValueError("invalid Desktop benchmark measurement: " + field)
    if not report["guest_ram_used_kib"] <= report["guest_ram_total_kib"] <= report["vm_memory_mib"] * 1024:
        raise ValueError("invalid guest memory totals")
    sha = report["source_commit"]
    if sha is not None and (not isinstance(sha, str) or not re.fullmatch(r"[a-f0-9]{40}", sha)):
        raise ValueError("invalid source commit")
    return report


def load(path):
    with path.open("rb") as stream:
        raw = stream.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise ValueError("Desktop benchmark report exceeds size limit")
    return validate(json.loads(raw))


def summary(current, baseline=None):
    comparisons = baseline is not None and all(current[k] == baseline[k] for k in IDENTITY)
    lines = [
        "### Desktop Live ISO measurements",
        f"One QEMU {current['accel']} run, {current['vm_memory_mib']} MiB assigned, "
        f"{current['vm_cpus']} vCPUs. Not a physical-hardware benchmark.", "",
        "| Metric | This run | Change vs. reference |",
        "| --- | ---: | ---: |",
    ]
    rows = (("ISO size", "iso_bytes", 1024**2, "MiB"),
            ("Guest RAM in use at desktop readiness", "guest_ram_used_kib", 1024, "MiB"),
            ("QEMU launch to visible KDE panel", "desktop_ready_ms", 1000, "s"),
            ("KDE panel to verified Settings window", "settings_after_desktop_ms", 1000, "s"))
    for label, key, scale, unit in rows:
        here = current[key]
        change = f"{(here - baseline[key]) / scale:+.1f} {unit}" if comparisons else "n/a"
        lines.append(f"| {label} | {here / scale:.1f} {unit} | {change} |")
    if comparisons:
        ref = baseline["source_commit"] or "local run (no commit recorded)"
        lines.extend(["", f"Reference: `{ref}`. Timings vary with runner load; deltas are informational."])
    elif baseline is not None:
        lines.extend(["", "Reference skipped: machine profile, memory, CPU count or acceleration differs."])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("current", type=Path)
    parser.add_argument("--baseline", type=Path)
    args = parser.parse_args()
    try:
        print(summary(load(args.current), load(args.baseline) if args.baseline else None))
    except (OSError, ValueError, RecursionError) as exc:
        sys.exit(f"Desktop benchmark: {exc}")


if __name__ == "__main__":
    main()
