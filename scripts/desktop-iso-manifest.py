#!/usr/bin/env python3
"""Create, verify, or stage the unsigned Lunara Desktop ISO artifact."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile

ISO = "lunara-amd64.iso"
PACKAGES = "packages.tsv"
MANIFEST = "desktop-iso-manifest.json"
ARTIFACT_FILES = (MANIFEST, "SHA256SUMS", PACKAGES, ISO)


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


def read_manifest(directory, expected_build=None):
    manifest = json.loads((directory / MANIFEST).read_text(encoding="utf-8"))
    if expected_build is not None:
        source, run_id, attempt = expected_build
        if (
            manifest["source"] != source
            or manifest["github_actions"] != {"run_id": run_id, "run_attempt": attempt}
        ):
            raise ValueError("manifest does not match the expected repository, commit, run, and attempt")
    return manifest


def verify_manifest(directory, expected_build=None):
    manifest = read_manifest(directory, expected_build)
    expected = build_manifest(
        directory,
        manifest["source"],
        manifest["github_actions"]["run_id"],
        manifest["github_actions"]["run_attempt"],
    )
    if manifest != expected:
        raise ValueError("artifact metadata or content does not match the manifest")
    return manifest


def stage_preview(directory, destination, expected_build):
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"stage destination already exists: {destination}")
    for name in ARTIFACT_FILES:
        path = directory / name
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"{name} must be a regular file in the extracted artifact")
    read_manifest(directory, expected_build)

    with tempfile.TemporaryDirectory(prefix=".lunara-stage-", dir=destination.parent) as temp:
        bundle = Path(temp) / "bundle"
        bundle.mkdir()
        for name in ARTIFACT_FILES:
            shutil.copyfile(directory / name, bundle / name)
        manifest = verify_manifest(bundle, expected_build)
        shutil.copyfile(Path(__file__), bundle / "desktop-iso-manifest.py")
        source, run_id, attempt = expected_build
        (bundle / "README.txt").write_text(
            "Lunara Desktop live preview (amd64)\n"
            f"Source: {source['repository']} @ {source['commit']}\n"
            f"GitHub Actions run {run_id}, attempt {attempt}\n"
            f"https://github.com/{source['repository']}/actions/runs/{run_id}/attempts/{attempt}\n"
            "\n"
            "Verify from this directory before booting:\n"
            "  sha256sum --check SHA256SUMS\n"
            "  python3 desktop-iso-manifest.py verify .\n"
            "\n"
            "This is a live QEMU-tested development preview, not an installer.\n"
            "Secure Boot is not supported. Physical hardware and its drivers have not\n"
            "been qualified by this check. Use a disposable VM for the first boot.\n"
            "\n"
            "Checksums and the unsigned manifest verify file consistency, not publisher\n"
            "authenticity. Check this build against the trusted Actions run above.\n",
            encoding="utf-8",
        )
        if destination.exists() or destination.is_symlink():
            raise FileExistsError(f"stage destination already exists: {destination}")
        bundle.rename(destination)
    return manifest


def add_build_arguments(parser):
    parser.add_argument("--repository", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--run-id", type=int, required=True)
    parser.add_argument("--run-attempt", type=int, required=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create")
    create.add_argument("directory", type=Path)
    add_build_arguments(create)
    verify = commands.add_parser("verify")
    verify.add_argument("directory", type=Path)
    stage = commands.add_parser("stage")
    stage.add_argument("directory", type=Path)
    stage.add_argument("destination", type=Path)
    add_build_arguments(stage)
    args = parser.parse_args()
    try:
        if args.command == "verify":
            manifest = verify_manifest(args.directory)
        else:
            source = {"repository": args.repository, "commit": args.commit}
            build = (source, args.run_id, args.run_attempt)
            if args.command == "create":
                manifest = build_manifest(args.directory, *build)
                path = args.directory / MANIFEST
                path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            else:
                manifest = stage_preview(args.directory, args.destination, build)
                print(f"Staged Desktop preview: {args.destination}")
    except (OSError, ValueError, TypeError, KeyError) as error:
        parser.exit(1, f"Desktop ISO manifest: {error}\n")
    item = manifest["files"][ISO]
    print(f"{ISO}: {item['size_bytes']} bytes, SHA-256 {item['sha256']}")


if __name__ == "__main__":
    main()
