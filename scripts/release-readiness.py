#!/usr/bin/env python3
"""Summarize same-candidate release evidence; never authorize publication."""
import argparse
import json
from pathlib import Path
import re

CHECKS = {
    "live_qemu_bios": "qemu-live",
    "live_qemu_uefi": "qemu-live",
    "live_qemu_kde_settings": "qemu-live",
    "installer_qemu_write_reboot": "qemu-installer-fixture",
    "installed_qemu_sddm_x11": "qemu-installer-fixture",
    "live_hardware_uefi": "physical-hardware",
    "installed_hardware_uefi": "physical-hardware",
    "secure_boot_hardware": "physical-secure-boot",
    "signed_apt_update": "isolated-package-test",
    "lmr_update_rollback": "isolated-package-test",
}
SOURCE = {
    "qemu-live": "github-actions",
    "qemu-installer-fixture": "github-actions",
    "physical-hardware": "manual-test-report",
    "physical-secure-boot": "manual-test-report",
    "isolated-package-test": "github-actions",
}
MAX_BYTES = 65536


def require(condition, message):
    if not condition:
        raise ValueError(message)


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate evidence key")
        result[key] = value
    return result


def summarize(doc, expected_commit):
    require(isinstance(doc, dict) and set(doc) == {"schema", "candidate", "checks", "known_limits"},
            "expected schema, candidate, checks and known_limits")
    require(type(doc["schema"]) is int and doc["schema"] == 1, "unsupported evidence schema")
    require(isinstance(doc["candidate"], str) and re.fullmatch(r"[a-f0-9]{40}", doc["candidate"]),
            "candidate must be a full lowercase Git SHA")
    require(doc["candidate"] == expected_commit, "candidate differs from the requested Git SHA")
    limits = doc["known_limits"]
    require(isinstance(limits, list) and all(nonempty(item) for item in limits),
            "known_limits must contain only nonempty strings")
    evidence = doc["checks"]
    require(isinstance(evidence, dict) and set(evidence) <= CHECKS.keys(), "unknown evidence check")
    matrix, blockers = {}, []
    for check, scope in CHECKS.items():
        if check not in evidence:
            matrix[check] = {"status": "not_run", "scope": scope, "detail": "No evidence was entered."}
            blockers.append(check)
            continue
        row = evidence[check]
        require(isinstance(row, dict), f"{check}: expected an evidence object")
        status = row.get("status")
        require(status in ("pass", "fail", "not_run", "blocked"), f"{check}: invalid status")
        require(nonempty(row.get("detail")), f"{check}: describe the observed result or blocker")
        if status in ("pass", "fail"):
            require(set(row) == {"status", "scope", "source", "ref", "commit", "detail"},
                    f"{check}: observed results require scope, source, ref, commit and detail")
            require(row["commit"] == expected_commit, f"{check}: evidence belongs to another commit")
            require(row["scope"] == scope and row["source"] == SOURCE[scope],
                    f"{check}: scope or source cannot prove this check")
            pattern = (r"gh:run/[1-9][0-9]*(?:/job/[1-9][0-9]*|/artifact/[1-9][0-9]*)"
                       if SOURCE[scope] == "github-actions" else r"hardware:[A-Za-z0-9._-]{3,100}")
            require(isinstance(row["ref"], str) and re.fullmatch(pattern, row["ref"]),
                    f"{check}: enter a typed CI job, artifact or hardware report ID")
        else:
            require(set(row) == {"status", "detail"}, f"{check}: no evidence refs for blocked or not-run checks")
        matrix[check] = {**row, "scope": scope, "status": "recorded_pass" if status == "pass" else status}
        if status != "pass":
            blockers.append(check)
    return {
        "schema": 1, "candidate": expected_commit,
        "readiness": "incomplete" if blockers else "manual_review_required",
        "release_authorized": False, "artifact_class": "development-only-not-a-release",
        "evidence_validation": "shape-and-scope-only; references were not fetched or independently attested",
        "blockers": blockers, "known_limits": limits, "checks": matrix,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("--commit", required=True, help="exact candidate Git SHA")
    parser.add_argument("--require-complete", action="store_true", help="exit 2 if required evidence is missing or negative")
    args = parser.parse_args()
    try:
        with args.evidence.open("rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
        require(len(raw) <= MAX_BYTES, "evidence file exceeds 64 KiB")
        report = summarize(json.loads(raw, object_pairs_hook=unique_object), args.commit)
    except (OSError, ValueError, RecursionError) as error:
        parser.exit(1, f"release readiness: {error}\n")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 2 if args.require_complete and report["blockers"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
