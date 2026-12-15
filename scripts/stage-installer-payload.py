#!/usr/bin/env python3
"""Stage and verify a Lunara install payload from an offline build rootfs."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import tempfile

IMAGE = "filesystem.squashfs"
VOLATILE = {"dev", "proc", "run", "sys", "tmp", "var/tmp"}
LIVE_UNITS = {
    "lunara-smoke.service", "lunara-desktop-ready.service",
    "lunara-installer-preflight.service", "lunara-live-tty.service",
}
LIVE_FILES = {
    "etc/sddm.conf", "etc/sddm.conf.d/99-lunara-preview.conf",
    "etc/systemd/system/sddm.service.d/99-lunara-preview.conf",
    "etc/xdg/autostart/lunara-desktop-ready.desktop",
    "etc/profile.d/lunara-live-tty.sh", "usr/lib/lunara/live-tty-shell",
    "usr/lib/lunara/smoke-check", "usr/lib/lunara/prepare-ci-session",
    "usr/lib/lunara/desktop-session-ready", "usr/lib/lunara/report-desktop-ready",
    "usr/lib/lunara/verify-x11", "usr/lib/lunara/installer-preflight.py",
    "usr/lib/lunara/installer-preflight-run", "usr/share/lunara/preview-sddm.conf",
}
DESKTOP_FILES = {
    "usr/share/xsessions/plasmax11.desktop": False,
    "usr/bin/kwin_x11": True,
    "usr/bin/plasmashell": True,
    "usr/bin/sddm": True,
}
SECRET_DIRS = {"home", "root/.ssh", "root/.gnupg", "etc/NetworkManager/system-connections"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unpack_mount(value):
    return re.sub(r"\\([0-7]{3})", lambda match: chr(int(match[1], 8)), value)


def check_link(path, relative, root):
    target = os.readlink(path)
    require(not (target == str(root) or target.startswith(str(root) + "/")),
            f"host snapshot symlink: {relative}")
    link = PurePosixPath(target)
    if link.is_absolute():
        # Absolute paths are interpreted relative to the installed root, not read.
        return
    depth = len(PurePosixPath(relative).parent.parts)
    for component in link.parts:
        depth += -1 if component == ".." else 1
        require(depth >= 0, f"symlink escapes rootfs: {relative}")


def rootfs_plan(root, mountinfo=None):
    require(root != Path("/") and root.is_dir(), "expected an offline rootfs directory")
    if mountinfo is None:
        mountinfo = Path("/proc/self/mountinfo").read_text()
    for line in mountinfo.splitlines():
        fields = line.split()
        require(len(fields) >= 5, "invalid mount inventory")
        mount = Path(unpack_mount(fields[4]))
        require(root not in mount.parents, f"nested mount in rootfs: {mount}")
    boot = root / "boot"
    require(boot.is_dir() and not boot.is_symlink(), "missing real /boot directory")
    kernels = sorted(boot.glob("vmlinuz-*"))
    require(len(kernels) == 1, "expected exactly one versioned kernel in /boot")
    version = kernels[0].name.removeprefix("vmlinuz-")
    require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.+~_-]{0,127}", version), "invalid kernel version")
    kernel, initrd = f"boot/vmlinuz-{version}", f"boot/initrd.img-{version}"
    for name in (kernel, initrd):
        path = root / name
        require(path.is_file() and not path.is_symlink() and path.stat().st_size > 0,
                f"missing or unsafe /{name}")
    excludes = set()
    device = root.stat().st_dev

    def visit(directory):
        for path in directory.iterdir():
            relative = path.relative_to(root).as_posix()
            st = path.lstat()
            require(st.st_dev == device, f"different filesystem at {relative}")
            if relative in LIVE_FILES or (
                relative.startswith("etc/systemd/system/") and path.name in LIVE_UNITS
            ):
                excludes.add(relative)
                continue
            if (relative.startswith("etc/ssh/ssh_host_")
                    or relative in {"root/.bash_history", "var/lib/systemd/random-seed"}):
                raise ValueError(f"private or machine-specific state: {relative}")
            if relative == "etc/machine-id":
                require(stat.S_ISREG(st.st_mode) and not st.st_size, "persistent /etc/machine-id present")
            if relative == "var/lib/dbus/machine-id" and not stat.S_ISLNK(st.st_mode):
                require(stat.S_ISREG(st.st_mode) and not st.st_size, "persistent DBus machine ID present")
            if relative in VOLATILE | SECRET_DIRS:
                require(stat.S_ISDIR(st.st_mode), f"expected real directory: {relative}")
                children = sorted(path.iterdir())
                require(relative not in SECRET_DIRS or not children, f"private state present in {relative}")
                excludes.update(child.relative_to(root).as_posix() for child in children)
                continue
            if stat.S_ISDIR(st.st_mode):
                visit(path)
            elif stat.S_ISLNK(st.st_mode):
                check_link(path, relative, root)
            else:
                require(stat.S_ISREG(st.st_mode), f"unsupported entry: {relative}")

    visit(root)
    return {"kernel_version": version, "kernel": kernel, "initrd": initrd}, sorted(excludes)


def check_desktop(root):
    for name, executable in DESKTOP_FILES.items():
        path = root / name
        info = path.lstat()
        require(stat.S_ISREG(info.st_mode) and info.st_size > 0
                and (not executable or info.st_mode & 0o111),
                f"missing usable KDE login component: /{name}")
    for name, unit in {
        "default.target": "graphical.target",
        "display-manager.service": "sddm.service",
    }.items():
        link = root / "etc/systemd/system" / name
        require(link.is_symlink() and PurePosixPath(os.readlink(link)).name == unit,
                f"installed desktop does not select {unit}")
    # Generated Lunara preview overrides must not even be present at this
    # packaging boundary; never turn a live autologin into an installed login.
    for name in sorted(LIVE_FILES):
        if "/sddm" in name:
            path = root / name
            require(not (path.exists() or path.is_symlink()),
                    f"live autologin override in desktop rootfs: /{name}")


def sha256(stream):
    digest = hashlib.sha256()
    for block in iter(lambda: stream.read(1024 * 1024), b""):
        digest.update(block)
    return digest.hexdigest()


def stage(root, output, epoch, metadata, excludes, *, require_desktop=False):
    require(0 <= epoch < 2**32, "SOURCE_DATE_EPOCH outside SquashFS range")
    require(not output.exists() and not output.is_symlink() and root not in output.parents and output != root,
            "output must be a new directory outside the source rootfs")
    env = os.environ.copy()
    env.pop("SOURCE_DATE_EPOCH", None)
    with tempfile.TemporaryDirectory(prefix=".lunara-payload-", dir=output.parent) as temp:
        result = Path(temp) / "payload"
        result.mkdir(mode=0o755)
        image = result / IMAGE
        command = ["mksquashfs", str(root), str(image), "-noappend", "-no-progress", "-processors", "1",
                   "-comp", "zstd", "-exit-on-error", "-mkfs-time", str(epoch), "-all-time", str(epoch)]
        subprocess.run(command + (["-e", *excludes] if excludes else []), env=env, check=True)
        verified_files = [metadata["kernel"], metadata["initrd"]]
        if require_desktop:
            verified_files.extend(DESKTOP_FILES)
        for name in verified_files:
            with (root / name).open("rb") as stream:
                expected = sha256(stream)
            with subprocess.Popen(["unsquashfs", "-processors", "1", "-cat", str(image), name],
                                  stdout=subprocess.PIPE) as process:
                actual = sha256(process.stdout)
                require(process.wait() == 0 and actual == expected,
                        f"payload /{name} does not match rootfs")
        with image.open("rb") as stream:
            digest = sha256(stream)
        (result / "SHA256SUMS").write_text(f"{digest}  {IMAGE}\n")
        manifest = {"schema": 1, "image": IMAGE, "sha256": digest,
                    "size_bytes": image.stat().st_size, **metadata}
        (result / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
        require(not output.exists() and not output.is_symlink(), "output already exists")
        result.rename(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rootfs", type=Path)
    parser.add_argument("output", nargs="?", type=Path)
    parser.add_argument("--check-source", action="store_true", help="only validate source and print the plan")
    parser.add_argument("--require-desktop", action="store_true", help="require normal KDE/X11 and SDDM files")
    args = parser.parse_args()
    try:
        root = args.rootfs.resolve(strict=True)
        metadata, excludes = rootfs_plan(root)
        if args.require_desktop:
            check_desktop(root)
        if args.check_source:
            require(args.output is None, "no output allowed in check-only mode")
            print(json.dumps({**metadata, "excludes": excludes}, sort_keys=True))
        else:
            require(args.output is not None, "specify an output directory or --check-source")
            value = os.environ.get("SOURCE_DATE_EPOCH", "")
            require(re.fullmatch(r"[0-9]{1,10}", value), "set SOURCE_DATE_EPOCH to a UTC timestamp")
            stage(root, args.output.parent.resolve(strict=True) / args.output.name, int(value), metadata, excludes,
                  require_desktop=args.require_desktop)
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        parser.exit(1, f"installer payload: {error}\n")


if __name__ == "__main__":
    main()
