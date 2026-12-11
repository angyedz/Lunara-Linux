#!/usr/bin/env python3
"""Archive installed-package source metadata and exact notices from a built rootfs."""

import argparse
from collections import deque
import contextlib
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tarfile
import tempfile


PACKAGE = re.compile(r"[a-z0-9][a-z0-9+.-]*(?::[a-z0-9][a-z0-9-]*)?")
LICENSE_NAME = re.compile(r"(?:LICENSE|LICENCE|COPYING|COPYRIGHT|NOTICE)(?:[._-].*)?", re.I)
MAX_NOTICE = 8 * 1024 * 1024
MAX_STATUS = 128 * 1024 * 1024
DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
FILE_FLAGS = os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW
GROUPS = {
    "project-root": (".",),
    "lunara-code-and-configuration": ("config", "desktop", "lpkg", "rootfs", "scripts"),
    "lunara-branding-and-assets": ("branding",),
}


class UnsafePath(ValueError):
    pass


@contextlib.contextmanager
def open_beneath(root_fd, path, *, directory=False):
    """Resolve links with rootfs semantics and use no-follow descriptor-relative opens."""
    todo = deque(path.split("/"))
    dirs = [os.dup(root_fd)]
    names = []
    traversed_links = 0
    try:
        while todo:
            name = todo.popleft()
            if name in ("", "."):
                continue
            if name == "..":
                if len(dirs) == 1:
                    raise UnsafePath("link attempts to traverse above root")
                os.close(dirs.pop())
                names.pop()
                continue
            mode = os.stat(name, dir_fd=dirs[-1], follow_symlinks=False).st_mode
            if stat.S_ISLNK(mode):
                traversed_links += 1
                if traversed_links > 40:
                    raise UnsafePath("link loop or more than 40 links")
                target = os.readlink(name, dir_fd=dirs[-1])
                if target.startswith("/"):
                    while len(dirs) > 1:
                        os.close(dirs.pop())
                    names.clear()
                todo.extendleft(reversed(target.split("/")))
                continue
            if todo:
                if not stat.S_ISDIR(mode):
                    raise UnsafePath("non-directory path component")
                dirs.append(os.open(name, DIR_FLAGS, dir_fd=dirs[-1]))
                names.append(name)
                continue
            if directory and not stat.S_ISDIR(mode):
                raise UnsafePath("not a directory")
            if not directory and not stat.S_ISREG(mode):
                raise UnsafePath("not a regular file")
            fd = os.open(name, DIR_FLAGS if directory else FILE_FLAGS, dir_fd=dirs[-1])
            try:
                if not directory and not stat.S_ISREG(os.fstat(fd).st_mode):
                    raise UnsafePath("not a regular file")
                yield fd, "/" + "/".join([*names, name])
            finally:
                os.close(fd)
            return
        if directory:
            yield dirs[-1], "/" + "/".join(names)
        else:
            raise UnsafePath("not a regular file")
    finally:
        for fd in reversed(dirs):
            os.close(fd)


def read_inside(root_fd, path, limit=MAX_NOTICE):
    with open_beneath(root_fd, path) as (fd, resolved):
        if os.fstat(fd).st_size > limit:
            raise UnsafePath("file exceeds size limit")
        with os.fdopen(os.dup(fd), "rb") as stream:
            data = stream.read(limit + 1)
        if len(data) > limit:
            raise UnsafePath("file exceeds size limit")
        return data, resolved


def package_records(root_fd):
    # Read only the completed target status file. In particular neither dpkg-query
    # nor archive paths can accidentally open the host package database.
    status, _ = read_inside(root_fd, "/var/lib/dpkg/status", MAX_STATUS)
    with tempfile.TemporaryDirectory(prefix="lunara-dpkg-status-") as db:
        (Path(db) / "status").write_bytes(status)
        result = subprocess.run(
            ["dpkg-query", f"--admindir={db}", "-W",
             r"-f=${db:Status-Status}\t${binary:Package}\t${Version}\t${Source}\t${source:Package}\t${source:Version}\n"],
            check=True, stdout=subprocess.PIPE, text=True, encoding="utf-8",
            env={**os.environ, "LC_ALL": "C"},
        )
    rows = {}
    for line in result.stdout.splitlines():
        installed, binary, version, source_field, source, source_version = line.split("\t")
        if installed != "installed":
            continue
        if not PACKAGE.fullmatch(binary) or binary in rows or not version:
            raise ValueError(f"invalid or duplicate installed package identity: {binary}")
        rows[binary] = {
            "package": binary,
            "version": version,
            "source": {
                "name": source or None,
                "version": source_version or None,
                "explicit_source_field": source_field or None,
                "status": "reported-by-dpkg" if source and source_version else "missing",
            },
            "project_component": "lunara-code-and-configuration" if binary == "lunara-lpkg" else None,
        }
    if not rows:
        raise ValueError("no installed packages in target dpkg status")
    return [rows[key] for key in sorted(rows)]


def add_bytes(archive, name, data):
    entry = tarfile.TarInfo(name)
    entry.size = len(data)
    entry.mode = 0o644
    archive.addfile(entry, io.BytesIO(data))


def add_json(archive, name, data):
    add_bytes(archive, name, (json.dumps(data, indent=2, sort_keys=True) + "\n").encode("utf-8"))


def preserve(archive, seen, data):
    digest = hashlib.sha256(data).hexdigest()
    entry = f"notice-text/{digest}.txt"
    if entry not in seen:
        add_bytes(archive, entry, data)
        seen.add(entry)
    return entry


def preserve_rootfs_notice(root_fd, path, archive, seen):
    result = {"path": path}
    try:
        data, resolved = read_inside(root_fd, path)
        result.update(status="included", resolved_path=resolved, archive_path=preserve(archive, seen, data))
    except FileNotFoundError:
        result.update(status="missing")
    except UnsafePath as error:
        result.update(status="unsafe-or-unsupported", reason=str(error))
    except OSError as error:
        result.update(status="unreadable", reason=error.strerror or type(error).__name__)
    return result


def notices_for_package(root_fd, package, archive, seen):
    # Multi-Arch packages may share the unqualified directory.
    names = dict.fromkeys((package, package.split(":", 1)[0]))
    attempts = []
    for name in names:
        notice = preserve_rootfs_notice(root_fd, f"/usr/share/doc/{name}/copyright", archive, seen)
        if notice["status"] == "included":
            return {"status": "included", "notice": notice, "other_attempts": attempts}
        attempts.append(notice)
    return {"status": "not-included", "attempts": attempts}


def common_licenses(root_fd, archive, seen):
    path = "/usr/share/common-licenses"
    try:
        with open_beneath(root_fd, path, directory=True) as (fd, _):
            names = sorted(os.listdir(fd))
    except FileNotFoundError:
        return {"status": "missing", "directory": path, "entries": []}
    except (OSError, UnsafePath) as error:
        return {"status": "unreadable", "directory": path, "entries": [], "reason": str(error)}
    return {"status": "scanned", "directory": path, "entries": [
        preserve_rootfs_notice(root_fd, f"{path}/{name}", archive, seen) for name in names
    ]}


def project_notices(project, archive):
    groups = []
    with contextlib.ExitStack() as stack:
        root_fd = os.open(project, DIR_FLAGS)
        stack.callback(os.close, root_fd)
        # Keep separately named project files in their own namespace even if
        # their bytes happen to match a file owned by a Debian package.
        for group, paths in GROUPS.items():
            items = []
            for part in paths:
                if part == ".":
                    candidates = ((project, (), sorted(os.listdir(root_fd))),)
                else:
                    if (project / part).is_symlink():
                        items.append({"path": part, "status": "unreadable", "reason": "symlinked source directory"})
                        continue
                    candidates = os.walk(project / part, followlinks=False)
                for current, dirs, names in candidates:
                    if isinstance(dirs, list):
                        dirs.sort()
                    for name in sorted(names):
                        if not LICENSE_NAME.fullmatch(name):
                            continue
                        relative = (Path(current) / name).relative_to(project).as_posix()
                        entry = {"path": relative}
                        try:
                            data, _ = read_inside(root_fd, relative)
                            archive_path = f"lunara-notice-text/{relative}"
                            add_bytes(archive, archive_path, data)
                            entry.update(status="included", archive_path=archive_path)
                        except (OSError, UnsafePath) as error:
                            entry.update(status="unreadable", reason=str(error))
                        items.append(entry)
            groups.append({
                "component": group,
                "scanned_project_paths": list(paths),
                "status": "notice-files-located" if any(item["status"] == "included" for item in items)
                          else "no-notice-file-located",
                "files": items,
            })
    return groups


def build_archive(rootfs, output, project, package_list=None):
    root_fd = os.open(rootfs, DIR_FLAGS)
    try:
        rows = package_records(root_fd)
        if package_list is not None:
            expected_package_list = "".join(
                f"{row['package']}\t{row['version']}\n" for row in rows
            )
            if package_list.read_bytes() != expected_package_list.encode("utf-8"):
                raise ValueError("installed package inventory does not match packages.tsv")
        seen = set()
        with tempfile.TemporaryDirectory(prefix=".lunara-notices-", dir=output.parent) as temp:
            path = Path(temp) / "package-notices.tar.gz"
            with path.open("wb") as stream, gzip.GzipFile(
                fileobj=stream, filename="", mode="wb", mtime=0
            ) as compressed, tarfile.open(fileobj=compressed, mode="w") as archive:
                for row in rows:
                    row["copyright"] = notices_for_package(root_fd, row["package"], archive, seen)
                common = common_licenses(root_fd, archive, seen)
                groups = project_notices(project, archive)
                missing_notices = sum(row["copyright"]["status"] != "included" for row in rows)
                missing_project = sum(group["status"] == "no-notice-file-located" for group in groups)
                add_json(archive, "package-sources.json", {
                    "schema_version": 1,
                    "installed_package_count": len(rows),
                    "missing_copyright_count": missing_notices,
                    "packages": rows,
                    "common_licenses": common,
                })
                add_json(archive, "lunara-project-notices.json", {
                    "schema_version": 1,
                    "components_without_located_notice": missing_project,
                    "components": groups,
                })
                add_bytes(archive, "README.txt", README.encode("utf-8"))
            path.replace(output)
    finally:
        os.close(root_fd)
    return len(rows), missing_notices, missing_project


README = """Lunara package copyright and source inventory

package-sources.json lists installed binary packages and their versions from
the completed target dpkg status, not packages removed with config files
left behind. Source name and version are dpkg's source:Package/source:Version;
Debian's implicit defaults can apply when the raw Source: field is absent.
This inventory does not locate or bundle corresponding source archives.

notice-text/ preserves exact bytes from packaged copyright and common license
files. JSON paths show which package and rootfs path point to each copy.
Missing, unsupported, or unreadable files are recorded, not reconstructed.

lunara-project-notices.json is separate from the installed package inventory.
It records conventionally named project notice files found in the indicated
source paths, or that none was located. It is not a classification of code,
art, fonts, or dependencies, nor a license grant, clearance to redistribute,
or statement that no other obligations apply.
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rootfs", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--package-list", type=Path,
                        help="require an exact match to the sorted installed packages.tsv")
    args = parser.parse_args()
    try:
        total, missing, project_missing = build_archive(
            args.rootfs, args.output, Path(__file__).resolve().parents[1], args.package_list
        )
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Package notice inventory: {error}\n")
    print(f"Installed packages: {total}")
    print(f"Missing package notices: {missing}")
    print(f"Lunara components without located notices: {project_missing}")


if __name__ == "__main__":
    main()
