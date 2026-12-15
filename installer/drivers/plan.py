#!/usr/bin/env python3
"""Read normalized Ubuntu driver fixture facts from stdin and emit a dry-run plan."""
import json
import re
import sys

MAX_BYTES = 16 * 1024
PCI_ID = r"[0-9a-f]{4}:[0-9a-f]{4}"
PCI_SLOT = r"[0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-7]"
ABI = r"[a-z0-9][a-z0-9.+~_-]{0,79}"
DRIVER = r"nvidia-driver-([0-9]{2,4}(?:-open)?)"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def matches(pattern, value):
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def fields(obj, keys, label):
    require(isinstance(obj, dict) and set(obj) == keys, f"invalid {label} fields")


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate driver inventory field")
        result[key] = value
    return result


def plan_driver(obj):
    fields(obj, {"schema", "target_kernel", "secure_boot", "gpus", "candidate"}, "inventory")
    require(type(obj["schema"]) is int and obj["schema"] == 1, "unsupported inventory schema")
    kernel = obj["target_kernel"]
    sb = obj["secure_boot"]
    require(matches(ABI, kernel), "invalid target kernel ABI")
    require(sb in ("enabled", "disabled", "unknown"), "invalid Secure Boot status")
    gpus = obj["gpus"]
    require(isinstance(gpus, list) and 1 <= len(gpus) <= 16, "expected 1 to 16 graphics devices")
    slots = set()
    for gpu in gpus:
        fields(gpu, {"slot", "pci_id", "attachment"}, "GPU")
        require(matches(PCI_SLOT, gpu["slot"]) and matches(PCI_ID, gpu["pci_id"]),
                "invalid GPU PCI identity")
        require(gpu["slot"] not in slots, "duplicate GPU PCI slot")
        slots.add(gpu["slot"])
        require(gpu["attachment"] in ("internal", "external", "unknown"), "invalid GPU attachment")

    candidate = obj["candidate"]
    if candidate is not None:
        fields(candidate, {"provider", "pci_id", "kernel_abi", "driver_package", "module_package",
                           "module_signature"}, "candidate")
        require(matches(PCI_ID, candidate["pci_id"]) and matches(ABI, candidate["kernel_abi"]),
                "invalid candidate GPU or ABI")
        require(matches(DRIVER, candidate["driver_package"])
                and matches(r"linux-modules-nvidia-[a-z0-9.+~-]+", candidate["module_package"]),
                "invalid Ubuntu NVIDIA package form")
        require(candidate["provider"] in ("ubuntu-archive", "other", "unknown")
                and candidate["module_signature"] in ("trusted", "unverified"),
                "invalid candidate provenance or signature state")
    result = {
        "schema": 1, "mode": "dry-run", "apply_allowed": False,
        "input_provenance": "caller-supplied fixture; not hardware or APT attestation",
        "target_kernel": kernel, "gpu_pci_ids": sorted(gpu["pci_id"] for gpu in gpus),
        "status": "review-required", "reason": "", "proposed_packages": [],
        "preserve_working_kernel_and_driver": True,
    }

    def done(status, reason):
        result.update(status=status, reason=reason)
        return result

    vendors = {gpu["pci_id"].split(":")[0] for gpu in gpus}
    if "10de" not in vendors and vendors <= {"8086", "1002"}:
        return done("native-stack", "intel-amd-native-stack-no-proprietary-package-proposed")
    if len(gpus) != 1:
        return done("review-required", "multi-gpu-including-hybrid-needs-review")
    gpu = gpus[0]
    if "10de" not in vendors:
        return done("review-required", "unknown-graphics-vendor")
    if gpu["attachment"] != "internal":
        return done("review-required", "external-or-unknown-gpu-attachment")
    if sb == "unknown":
        return done("review-required", "secure-boot-state-unknown")
    if candidate is None or candidate["provider"] != "ubuntu-archive":
        return done("review-required", "no-ubuntu-archive-candidate")
    if candidate["pci_id"] != gpu["pci_id"] or candidate["kernel_abi"] != kernel:
        return done("review-required", "candidate-pci-id-or-kernel-abi-mismatch")
    branch = re.fullmatch(DRIVER, candidate["driver_package"])[1]
    if candidate["module_package"] != f"linux-modules-nvidia-{branch}-{kernel}":
        return done("review-required", "prebuilt-module-does-not-match-driver-and-kernel")
    if candidate["module_signature"] != "trusted":
        return done("review-required", "prebuilt-module-signature-not-established")
    result["proposed_packages"] = [candidate["driver_package"], candidate["module_package"]]
    return done("candidate-only", "fixture-candidate-matches-pci-and-target-kernel")


# This is the upstream NVIDIA release from the resolved artifacts, not either
# Ubuntu package revision. A series number alone is intentionally rejected.
NVIDIA_RELEASE = r"[0-9]{2,4}\.[0-9]{1,4}(?:\.[0-9]{1,4})?"


def plan_driver_transition(obj):
    fields(obj, {"schema", "target_kernel", "fallback_kernel", "secure_boot",
                 "gpus", "candidate", "userspace_release", "modules"}, "transition inventory")
    require(type(obj["schema"]) is int and obj["schema"] == 2, "unsupported transition schema")
    target, fallback = obj["target_kernel"], obj["fallback_kernel"]
    require(fallback is None or matches(ABI, fallback), "invalid fallback ABI")
    release = obj["userspace_release"]
    require(release is None or matches(NVIDIA_RELEASE, release), "invalid NVIDIA userspace release")
    records = obj["modules"]
    require(isinstance(records, list) and len(records) <= 2, "expected at most two module records")
    modules = {}
    for record in records:
        fields(record, {"abi", "package", "release", "provider", "signature"}, "module record")
        abi = record["abi"]
        require(matches(ABI, abi) and abi in (target, fallback), "module ABI not in selected boot plan")
        require(abi not in modules, "duplicate module ABI")
        require(matches(r"linux-modules-nvidia-[a-z0-9.+~-]+", record["package"])
                and matches(NVIDIA_RELEASE, record["release"]), "invalid module package or release")
        require(record["provider"] in ("ubuntu-archive", "other", "unknown")
                and record["signature"] in ("trusted", "unverified"), "invalid module evidence")
        modules[abi] = record

    base = {key: obj[key] for key in ("target_kernel", "secure_boot", "gpus", "candidate")}
    result = plan_driver(dict(base, schema=1))
    result.update(schema=2, fallback_kernel=fallback if fallback != target else None,
                  graphics_boot_verified=False, checked_module_abis=[])
    if result["status"] != "candidate-only":
        return result
    proposed = result["proposed_packages"]
    result["proposed_packages"] = []

    def defer(reason):
        return dict(result, status="review-required", reason=reason)

    if fallback is None or fallback == target:
        return defer("no-distinct-recovery-kernel")
    if release is None:
        return defer("nvidia-userspace-release-not-established")
    branch = re.fullmatch(DRIVER, proposed[0])[1]
    for role, abi in (("default", target), ("fallback", fallback)):
        module = modules.get(abi)
        if module is None:
            return defer(f"{role}-nvidia-module-missing")
        if (module["package"] != f"linux-modules-nvidia-{branch}-{abi}"
                or module["provider"] != "ubuntu-archive" or module["signature"] != "trusted"):
            return defer(f"{role}-nvidia-module-package-or-trust-mismatch")
        if module["release"] != release:
            return defer(f"{role}-nvidia-module-userspace-release-mismatch")
        result["checked_module_abis"].append(abi)
    return dict(result, status="candidate-only", reason="both-kernel-modules-match-userspace-fixture",
                proposed_packages=[proposed[0], modules[target]["package"], modules[fallback]["package"]])


def main():
    try:
        raw = sys.stdin.buffer.read(MAX_BYTES + 1)
        require(len(raw) <= MAX_BYTES, "driver inventory exceeds 16 KiB")
        document = json.loads(raw, object_pairs_hook=unique_object)
        planner = plan_driver_transition if isinstance(document, dict) and document.get("schema") == 2 else plan_driver
        result = planner(document)
    except (OSError, ValueError, RecursionError) as error:
        print(f"Lunara driver plan: {error}", file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
