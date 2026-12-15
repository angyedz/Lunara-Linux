"""Private copy and APT unpack enforcement for one explicitly supplied DEB."""

import contextlib
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import stat
import subprocess
import sys
import tempfile

import apt_guard
import runtime

DPKG_DEB = "/usr/bin/dpkg-deb"
MAX_DEB_BYTES = 4 * 1024**3


def explicit_deb(value):
    return value.endswith(".deb") and value.startswith(("./", "../", "/"))


def digest(path):
    result = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


@contextlib.contextmanager
def stage(source, parent):
    runtime.check(explicit_deb(source), "use an explicit local .deb path, e.g. ./app.deb")
    parent = Path(parent)
    parent_info = parent.lstat()
    runtime.check(stat.S_ISDIR(parent_info.st_mode) and parent_info.st_uid == os.geteuid()
                  and not parent_info.st_mode & 0o022, "unsafe local DEB staging directory")
    # Open only once, without following a final symlink or blocking on a FIFO.
    fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    with os.fdopen(fd, "rb") as original, tempfile.TemporaryDirectory(
            prefix=".local-deb-", dir=parent) as tmp:
        before = os.fstat(original.fileno())
        runtime.check(stat.S_ISREG(before.st_mode) and 0 < before.st_size <= MAX_DEB_BYTES,
                      "local DEB must be a non-empty regular file no larger than 4 GiB")
        local = Path(tmp) / "input.deb"
        with local.open("xb") as snapshot:
            remaining = before.st_size
            while remaining:
                chunk = original.read(min(remaining, 1024 * 1024))
                runtime.check(chunk, "local DEB changed during staging")
                snapshot.write(chunk)
                remaining -= len(chunk)
            after = os.fstat(original.fileno())
            runtime.check((before.st_size, before.st_mtime_ns, before.st_ctime_ns)
                          == (after.st_size, after.st_mtime_ns, after.st_ctime_ns),
                          "local DEB changed during staging")
        # APT's unprivileged reader can read the archive but cannot modify it.
        local.chmod(0o644)
        local.parent.chmod(0o755)
        yield local


def identity(path):
    raw = subprocess.check_output([DPKG_DEB, "--show",
                                  "--showformat=${Package} ${Version} ${Architecture}", str(path)],
                                 text=True, env=dict(os.environ, LC_ALL="C")).split(" ")
    runtime.check(len(raw) == 3 and re.fullmatch(r"[a-z0-9][a-z0-9+.-]+", raw[0])
                  and re.fullmatch(r"[0-9][a-zA-Z0-9.+:~\-]*", raw[1])
                  and re.fullmatch(r"(?:[a-z0-9]+-)*[a-z0-9]+", raw[2]),
                  "invalid DEB package identity")
    return raw


def plan_version(plan, name, arch, native):
    # APT's simulation omits the suffix for native and Architecture: all.
    keys = [f"{name}:{arch}"]
    if arch in (native, "all"):
        keys.append(name)
    return {plan[key] for key in keys if key in plan}


def prepare(apt_args, modules, local):
    changes, native = apt_guard.check_plan(apt_args, modules, always=True)
    name, version, arch = identity(local)
    runtime.check(plan_version(changes, name, arch, native) == {version},
                  "APT did not select this local DEB for installation")
    runtime.check(None not in changes.values(), "local DEB installation must not remove packages")
    approved = local.parent / "plan.json"
    approved.write_text(json.dumps({"packages": changes, "native": native,
                                    "local": [name, version, arch], "sha256": digest(local)}))
    approved.chmod(0o600)
    # APT runs this under its dpkg lock, before handing any unpack batch to dpkg.
    # Protocol 1 gives one actual archive filename per line, not simulated names.
    hook = shlex.join(("/usr/bin/python3", str(Path(__file__).resolve()), str(approved)))
    return apt_args[:1] + ["-o", "DPkg::Pre-Install-Pkgs::=" + hook] + apt_args[1:]


def verify_archives(approved, paths):
    for line in paths:
        path = line.rstrip("\n")
        runtime.check(path.startswith("/") and path.endswith(".deb"),
                      "unsupported APT pre-install hook input")
        name, version, arch = identity(path)
        runtime.check(plan_version(approved["packages"], name, arch, approved["native"])
                      == {version}, f"APT unpack differs from the approved plan: {name}:{arch}")
        if name == approved["local"][0]:
            runtime.check([name, version, arch] == approved["local"]
                          and digest(path) == approved["sha256"],
                          "APT selected different bytes for the local DEB")


if __name__ == "__main__":
    try:
        verify_archives(json.loads(Path(sys.argv[1]).read_text()), sys.stdin)
    except (runtime.Error, OSError, ValueError, subprocess.SubprocessError) as exc:
        print("lpkg: refusing APT unpack:", exc, file=sys.stderr)
        sys.exit(1)
