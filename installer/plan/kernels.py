#!/usr/bin/env python3
"""Evaluate Resolute GA/HWE fixture facts; no APT, boot or installation changes."""
import json
import re
import sys
from plan import MAX_PLAN, unique_object

SUITE = "resolute"
POCKETS = {SUITE, f"{SUITE}-updates", f"{SUITE}-security"}
META = {"ga": "linux-image-generic", "hwe": "linux-image-generic-hwe-26.04"}
ABI = re.compile(r"(\d{1,3})\.(\d{1,3})\.(\d{1,3})-(\d{1,5})-generic", re.ASCII)


def expect(condition, message):
    if not condition:
        raise ValueError(message)


def abi_tuple(value):
    match = ABI.fullmatch(value) if isinstance(value, str) else None
    expect(match is not None, "expected a resolved generic kernel ABI")
    return tuple(map(int, match.groups()))


def archive_candidate(value, track):
    expect(isinstance(value, dict) and set(value) == {"meta", "abi", "pocket", "available_offline"},
           f"invalid {track} kernel record")
    expect(value["meta"] == META[track] and value["pocket"] in POCKETS,
           f"{track}: only ordinary published Resolute pockets are allowed")
    expect(type(value["available_offline"]) is bool, f"{track}: missing offline availability fact")
    return abi_tuple(value["abi"])


def kernel_plan(document):
    expect(isinstance(document, dict) and set(document) == {"schema", "suite", "ga", "hwe", "previous"},
           "invalid kernel input")
    expect(type(document["schema"]) is int and document["schema"] == 1 and document["suite"] == SUITE,
           "expected Resolute kernel facts, schema 1")
    ga, hwe, previous = (document[x] for x in ("ga", "hwe", "previous"))
    ga_ver = archive_candidate(ga, "ga")
    hwe_ver = archive_candidate(hwe, "hwe") if hwe is not None else None
    if previous is not None:
        expect(isinstance(previous, dict) and set(previous) == {"abi", "boot_observed", "archive_supported"},
               "invalid previous kernel record")
        abi_tuple(previous["abi"])
        expect(type(previous["boot_observed"]) is bool and type(previous["archive_supported"]) is bool,
               "previous kernel facts must be explicit")
    result = {"schema": 1, "mode": "dry-run", "apply_allowed": False,
              "input_provenance": "caller-supplied fixture; not APT or boot attestation",
              "default": None, "fallback": None, "boot_verified": False}
    if not ga["available_offline"]:
        return dict(result, reason="ga-offline-image-not-available")
    result["default"] = {"track": "ga", "abi": ga["abi"], "meta": ga["meta"]}
    distinct_hwe = hwe_ver is not None and hwe_ver[:2] > ga_ver[:2]
    if distinct_hwe and hwe["available_offline"]:
        result["default"] = {"track": "hwe", "abi": hwe["abi"], "meta": hwe["meta"]}
        result["fallback"] = {"track": "ga", "abi": ga["abi"], "meta": ga["meta"]}
        return dict(result, reason="distinct-hwe-and-ga-available-offline")
    if previous and previous["boot_observed"] and previous["archive_supported"] and previous["abi"] != ga["abi"]:
        result["fallback"] = {"track": "previous-tested", "abi": previous["abi"], "meta": None}
    return dict(result, reason="distinct-hwe-not-available-offline" if distinct_hwe
                else "no-distinct-newer-hwe-track")


def main():
    try:
        raw = sys.stdin.buffer.read(MAX_PLAN + 1)
        expect(len(raw) <= MAX_PLAN, "kernel inventory exceeds 16 KiB")
        facts = json.loads(raw, object_pairs_hook=unique_object)
        print(json.dumps(kernel_plan(facts), sort_keys=True))
    except (OSError, ValueError, RecursionError, TypeError) as error:
        print(f"Lunara kernel plan: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
