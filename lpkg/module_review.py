"""Offline inspection, never authorization or execution of a local LMR bundle."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import PurePosixPath
import stat
import tempfile
from zipfile import BadZipFile, LargeZipFile, ZIP_DEFLATED, ZIP_STORED, ZipFile
import zlib

import runtime

MAX_ARCHIVE = runtime.MAX_TOTAL + 16 * 1024 * 1024
CHUNK = 1024 * 1024
POLICIES = {
    "isolated": {
        "execution_user": "dynamic-user",
        "network": "private-network; unix sockets only",
        "host_writes": "protected system; private tmp and module state are writable",
        "install_flags": ["--trust-code"],
    },
    "hybrid": {
        "execution_user": "dynamic-user",
        "network": "host network (including local services), not egress-only",
        "host_writes": "protected system; private tmp and module state are writable",
        "install_flags": ["--trust-code", "--allow-network"],
    },
    "native": {
        "execution_user": "root",
        "network": "host network; no LMR network isolation",
        "host_writes": "root access to host files and configuration",
        "install_flags": ["--trust-code", "--trust-root"],
    },
}
MANIFEST = PurePosixPath("module.json")
SETTINGS = PurePosixPath("config/settings.json")


def fingerprint(stream):
    digest = hashlib.sha256()
    size = 0
    while chunk := stream.read(CHUNK):
        size += len(chunk)
        runtime.check(size <= MAX_ARCHIVE, "review bundle exceeds 80 MiB")
        digest.update(chunk)
    stream.seek(0)
    return digest.hexdigest()


@contextmanager
def reviewed_snapshot(path, expected):
    """Use only the hashed private copy; never reopen the user's bundle for install."""
    if not isinstance(expected, str) or len(expected) != 64 or any(
            ch not in "0123456789abcdefABCDEF" for ch in expected):
        raise runtime.Error("--expect-sha256 requires exactly 64 hexadecimal digits")
    fd = os.open(path, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        initial = os.fstat(fd)
        runtime.check(stat.S_ISREG(initial.st_mode),
                      "pinned import requires a regular, non-symlink bundle")
        runtime.check(initial.st_size <= MAX_ARCHIVE, "pinned import bundle exceeds 80 MiB")
        with open(f"/proc/self/fd/{fd}", "rb") as source, tempfile.TemporaryFile() as copy:
            digest = hashlib.sha256()
            size = 0
            while chunk := source.read(CHUNK):
                size += len(chunk)
                runtime.check(size <= MAX_ARCHIVE, "pinned import bundle exceeds 80 MiB")
                digest.update(chunk)
                copy.write(chunk)
            runtime.check(digest.hexdigest() == expected.lower(),
                          "bundle SHA-256 differs from the reviewed digest; review the file again")
            copy.seek(0)
            yield copy
    finally:
        os.close(fd)


def read_archive(stream):
    with ZipFile(stream) as archive:
        members = runtime.bundle_members(archive)
        info = {}
        for path, item in members.items():
            runtime.check(item.compress_type in {ZIP_STORED, ZIP_DEFLATED},
                          "review supports stored or DEFLATE ZIP members only")
            metadata = path in {MANIFEST, SETTINGS}
            if metadata:
                runtime.check(item.file_size <= runtime.MAX_MANIFEST, "bundle metadata too large")
            data = bytearray() if metadata else None
            size = 0
            with archive.open(item) as source:
                while chunk := source.read(CHUNK):
                    size += len(chunk)
                    runtime.check(size <= item.file_size, "invalid bundle member length")
                    if metadata:
                        data.extend(chunk)
            runtime.check(size == item.file_size, "invalid bundle member length")
            if metadata:
                info[path] = runtime.json_load(data)
        obj = runtime.validate(info[MANIFEST])
        runtime.check(PurePosixPath(obj["entrypoint"]) in members, "missing entrypoint")
        if SETTINGS in info:
            runtime.validate_settings(info[SETTINGS])
        return obj, SETTINGS in info


def report(path):
    # Inspect before opening, and keep the same inode when reading. Refuse
    # final symlinks, pipes, devices, and oversized input without opening them.
    fd = os.open(path, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        initial = os.fstat(fd)
        runtime.check(stat.S_ISREG(initial.st_mode), "review requires a regular, non-symlink bundle")
        runtime.check(initial.st_size <= MAX_ARCHIVE, "review bundle exceeds 80 MiB")
        with open(f"/proc/self/fd/{fd}", "rb") as stream:
            digest = fingerprint(stream)
            obj, settings = read_archive(stream)
        final = os.fstat(fd)
        runtime.check((initial.st_size, initial.st_mtime_ns, initial.st_ctime_ns)
                      == (final.st_size, final.st_mtime_ns, final.st_ctime_ns),
                      "bundle changed while being reviewed")
    finally:
        os.close(fd)
    return {
        "schema": 1,
        "source": "local-file",
        "signature_status": "not-verified",
        "sha256": digest,
        "trust_granted": False,
        "module": {"id": obj["id"], "name": obj["name"], "version": obj["version"],
                   "mode": obj["mode"], "entrypoint": obj["entrypoint"],
                   "declared_permissions": obj.get("permissions", []),
                   "packages": [{"name": pkg, "bounds": obj.get("package_versions", {}).get(pkg, {})}
                                for pkg in obj["packages"]],
                   "requires": obj.get("requires", []), "conflicts": obj.get("conflicts", []),
                   "settings_card": settings},
        "runtime_policy": POLICIES[obj["mode"]],
    }


def show(args):
    try:
        result = report(args.bundle)
    except (runtime.Error, OSError, ValueError, RuntimeError, BadZipFile, LargeZipFile, EOFError, zlib.error) as exc:
        # A ZIP name or JSON key can contain terminal control characters.
        safe = "".join(ch if ch.isprintable() else repr(ch)[1:-1] for ch in str(exc)[:1000])
        raise runtime.Error("module review: " + safe) from exc
    if args.json:
        print(json.dumps(result, ensure_ascii=False))
        return
    row, policy = result["module"], result["runtime_policy"]
    print(f"{row['id']}  {row['version']}  ({row['mode']})")
    print("Source: local file; signature not verified. Nothing has been trusted or installed.")
    print("SHA-256:", result["sha256"])
    print("Entrypoint:", row["entrypoint"])
    print("Manifest permissions:", ", ".join(row["declared_permissions"]) or "none")
    print("If separately installed and started:")
    for key in ("execution_user", "network", "host_writes"):
        print(f"  {key.replace('_', ' ').capitalize()}: {policy[key]}")
    for title, items in (("Module dependencies", row["requires"]), ("Conflicts", row["conflicts"])):
        print(f"{title}:", ", ".join(items) or "none")
    print("DEB requirements:")
    for package in row["packages"]:
        bounds = package["bounds"]
        constraints = [f"{symbol} {bounds[key]}" for key, symbol in (("min", ">="), ("before", "<"))
                       if key in bounds]
        print("  " + package["name"] + ((" " + " and ".join(constraints)) if constraints else ""))
    if not row["packages"]:
        print("  none")
    print("Subsequent local install would require:", ", ".join(policy["install_flags"]))
    print("This is not a code safety audit, publisher verification, or permission to activate it.")
