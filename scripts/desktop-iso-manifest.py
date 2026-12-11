#!/usr/bin/env python3
"""Create or verify the unsigned Lunara desktop CI artifact manifest."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

ISO = "lunara-amd64.iso"
PACKAGES = "packages.tsv"
MANIFEST = "desktop-iso-manifest.json"


def identify(path):
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
            size += len(chunk)
    if not size:
        raise ValueError(f"{path.name} is empty")
    return {"size_bytes": size, "sha256": digest.hexdigest()}


def build_manifest(directory, source, run_id, attempt):
    if not isinstance(source, dict) or set(source) != {"repository", "commit"}:
        raise ValueError("invalid source fields")
    if not isinstance(source["repository"], str) or not re.fullmatch(
        r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", source["repository"]
    ):
        raise ValueError("invalid source repository")
    if not isinstance(source["commit"], str) or not re.fullmatch(
        r"[a-f0-9]{40}", source["commit"]
    ):
        raise ValueError("invalid source commit")
    if any(type(value) is not int or value < 1 for value in (run_id, attempt)):
        raise ValueError("run ID and attempt must be positive integers")

    iso = identify(directory / ISO)
    expected_line = f"{iso['sha256']}  {ISO}\n"
    if (directory / "SHA256SUMS").read_text(encoding="ascii") != expected_line:
        raise ValueError("SHA256SUMS does not match the ISO")
    return {
        "schema_version": 1,
        "profile": "desktop",
        "architecture": "amd64",
        "source": source,
        "github_actions": {"run_id": run_id, "run_attempt": attempt},
        "files": {ISO: iso, PACKAGES: identify(directory / PACKAGES)},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create")
    create.add_argument("directory", type=Path)
    create.add_argument("--repository", required=True)
    create.add_argument("--commit", required=True)
    create.add_argument("--run-id", type=int, required=True)
    create.add_argument("--run-attempt", type=int, required=True)
    verify = commands.add_parser("verify")
    verify.add_argument("directory", type=Path)
    args = parser.parse_args()
    path = args.directory / MANIFEST
    try:
        if args.command == "create":
            manifest = build_manifest(
                args.directory,
                {"repository": args.repository, "commit": args.commit},
                args.run_id,
                args.run_attempt,
            )
            path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        else:
            manifest = json.loads(path.read_text(encoding="utf-8"))
            expected = build_manifest(
                args.directory,
                manifest["source"],
                manifest["github_actions"]["run_id"],
                manifest["github_actions"]["run_attempt"],
            )
            if manifest != expected:
                raise ValueError("artifact metadata or content does not match the manifest")
    except (OSError, ValueError, TypeError, KeyError) as error:
        parser.exit(1, f"Desktop ISO manifest: {error}\n")
    item = manifest["files"][ISO]
    print(f"{ISO}: {item['size_bytes']} bytes, SHA-256 {item['sha256']}")


if __name__ == "__main__":
    main()
