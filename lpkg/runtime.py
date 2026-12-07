#!/usr/bin/python3
"""Lunara Module Runtime: local, reviewed service bundles."""
import argparse
import contextlib
import fcntl
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path("/var/lib/lunara/modules")
DATA = Path("/var/lib/lunara-runtime")
ID = re.compile(r"[a-z0-9][a-z0-9-]{0,47}")
PART = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
PACKAGE = re.compile(r"[a-z0-9][a-z0-9+.-]{1,127}")
MAX_FILE = 16 * 1024 * 1024
MAX_TOTAL = 64 * 1024 * 1024
MAX_MANIFEST = 64 * 1024
DIRS = {"bin", "lib", "config", "assets"}
SYSTEMCTL = "/usr/bin/systemctl"


class Error(Exception):
    pass


def check(ok, message):
    if not ok:
        raise Error(message)


def json_load(data):
    check(len(data) <= MAX_MANIFEST, "manifest too large")
    def pairs(items):
        result = {}
        for key, value in items:
            check(key not in result, "duplicate JSON key: " + key)
            result[key] = value
        return result
    return json.loads(data, object_pairs_hook=pairs)


def module_id(key):
    check(isinstance(key, str) and ID.fullmatch(key), "invalid module ID")
    return key


def relative_path(path):
    check(isinstance(path, str) and len(path) <= 512, "invalid path")
    parts = path.split("/")
    check(len(parts) <= 12 and all(PART.fullmatch(x) for x in parts), "unsafe path: " + path)
    return PurePosixPath(*parts)


def validate(obj):
    check(isinstance(obj, dict) and set(obj) == {
        "schema", "kind", "id", "name", "version", "mode", "entrypoint", "packages"
    }, "unexpected or missing runtime manifest fields")
    check(type(obj["schema"]) is int and obj["schema"] == 1
          and obj["kind"] == "runtime-module", "unsupported runtime schema")
    module_id(obj["id"])
    for key in ("name", "version"):
        check(isinstance(obj[key], str) and 0 < len(obj[key]) <= 128
              and obj[key].isprintable(), "invalid " + key)
    check(obj["mode"] in ("isolated", "native"), "unsupported runtime mode")
    path = relative_path(obj["entrypoint"])
    check(len(path.parts) >= 2 and path.parts[0] == "bin", "entrypoint must be under bin/")
    packages = obj["packages"]
    check(isinstance(packages, list) and len(packages) <= 128
          and all(isinstance(p, str) and PACKAGE.fullmatch(p) for p in packages),
          "invalid DEB dependency list")
    check(len(set(packages)) == len(packages), "duplicate DEB dependency")
    return obj


def read_manifest(path):
    with path.open("rb") as stream:
        return validate(json_load(stream.read(MAX_MANIFEST + 1)))


def unpack(bundle, target):
    """Extract only bounded, regular files. Never trust archive permissions."""
    with zipfile.ZipFile(bundle) as archive:
        items = archive.infolist()
        check(0 < len(items) <= 512, "invalid file count")
        check(sum(item.file_size for item in items) <= MAX_TOTAL, "bundle too large")
        seen = set()
        for item in items:
            check(not item.flag_bits & 1, "encrypted archives unsupported")
            path = relative_path(item.filename)
            check(path not in seen, "duplicate bundle path")
            seen.add(path)
            check(not item.is_dir() and stat.S_IFMT(item.external_attr >> 16)
                  in (0, stat.S_IFREG), "only regular files allowed")
            check(item.file_size <= MAX_FILE, "file too large")
            check(str(path) == "module.json" or
                  (len(path.parts) >= 2 and path.parts[0] in DIRS),
                  "unsupported bundle path: " + str(path))
            destination = target / path
            destination.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
            with archive.open(item) as source, destination.open("xb") as out:
                data = source.read(MAX_FILE + 1)
                check(len(data) == item.file_size and len(data) <= MAX_FILE, "invalid file size")
                out.write(data)
            destination.chmod(0o644)
        check(PurePosixPath("module.json") in seen, "missing module.json")
        manifest = read_manifest(target / "module.json")
        entrypoint = target / manifest["entrypoint"]
        check(entrypoint.is_file(), "missing entrypoint")
        # Only bin files are executable; mode bits from ZIP are ignored.
        for path in (target / "bin").rglob("*"):
            if path.is_file():
                path.chmod(0o755)
        return manifest


def run(args, capture=False, check_exit=True):
    return subprocess.run(args, check=check_exit, text=True,
                          stdout=subprocess.PIPE if capture else None)


def missing_packages(manifest):
    missing = []
    for package in manifest["packages"]:
        result = run(["/usr/bin/dpkg-query", "-W", "-f=$" + "{db:Status-Status}", package],
                     capture=True, check_exit=False)
        if result.returncode or result.stdout != "installed":
            missing.append(package)
    return missing


def unit(manifest):
    return "lunara-module-" + manifest["mode"] + "@" + manifest["id"] + ".service"


def ctl(*args, capture=False):
    return run([SYSTEMCTL, *args], capture=capture)


def unit_state(manifest):
    result = ctl("show", "-p", "LoadState", "-p", "ActiveState", "-p", "UnitFileState",
                 unit(manifest), capture=True)
    values = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
    check(values.get("LoadState") == "loaded", "runtime service template is not loaded")
    return values


def safe_mode():
    return "lunara.modules=off" in Path("/proc/cmdline").read_text().split()


class Store:
    def __init__(self, directory=ROOT):
        self.directory = directory

    @contextlib.contextmanager
    def lock(self):
        self.directory.mkdir(mode=0o755, parents=True, exist_ok=True)
        with (self.directory / ".lock").open("a") as stream:
            fcntl.flock(stream, fcntl.LOCK_EX)
            yield

    def get(self, key):
        path = self.directory / module_id(key) / "module.json"
        check(path.is_file(), "runtime module not installed: " + key)
        obj = read_manifest(path)
        check(obj["id"] == key, "installed module ID mismatch")
        return obj

    def entries(self):
        if not self.directory.exists():
            return []
        return [self.get(path.name) for path in sorted(self.directory.iterdir())
                if path.is_dir() and ID.fullmatch(path.name)]

    def install(self, bundle, trust_root=False):
        with self.lock():
            temp = Path(tempfile.mkdtemp(prefix=".import-", dir=self.directory))
            try:
                obj = unpack(bundle, temp)
                check(obj["mode"] != "native" or trust_root,
                      "native modules run as root; explicit --trust-root required")
                destination = self.directory / obj["id"]
                check(not destination.exists(), "module already installed")
                missing = missing_packages(obj)
                check(not missing, "install DEBs separately via lpkg: " + ", ".join(missing))
                temp.chmod(0o755)
                temp.rename(destination)
                return obj
            finally:
                if temp.exists():
                    shutil.rmtree(temp)

    def remove(self, key):
        with self.lock():
            obj = self.get(key)
            status = unit_state(obj)
            check(status.get("ActiveState") in ("inactive", "failed"),
                  "stop module before removing")
            check(status.get("UnitFileState") == "disabled",
                  "disable module before removing")
            shutil.rmtree(self.directory / key)


def launch(store, key, mode):
    obj = store.get(key)
    check(obj["mode"] == mode, "runtime mode mismatch")
    check(not safe_mode(), "runtime suppressed in safe mode")
    missing = missing_packages(obj)
    check(not missing, "missing DEB dependencies: " + ", ".join(missing))
    directory = store.directory / key
    executable = directory / obj["entrypoint"]
    check(executable.is_file(), "entrypoint missing")
    env = os.environ.copy()
    env["LUNARA_MODULE_DIR"] = str(directory)
    env["LUNARA_MODULE_DATA"] = env.get("STATE_DIRECTORY", str(DATA / key))
    env["PATH"] = str(directory / "bin") + ":/usr/bin:/bin"
    # No shell interpolation or automatic library injection into host processes.
    os.chdir(directory)
    os.execve(executable, [str(executable)], env)


def require_root():
    check(os.geteuid() == 0, "root required; use sudo lpkg runtime")


def main():
    parser = argparse.ArgumentParser(prog="lpkg runtime")
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("list")
    imp = sub.add_parser("install", help="install a reviewed local .lmod ZIP bundle")
    imp.add_argument("bundle", type=Path)
    imp.add_argument("--trust-code", action="store_true", required=True)
    imp.add_argument("--trust-root", action="store_true")
    for action in ("inspect", "enable", "disable", "start", "stop", "restart", "status", "logs", "remove"):
        sub.add_parser(action).add_argument("id")
    runner = sub.add_parser("run-service", help=argparse.SUPPRESS)
    runner.add_argument("id")
    runner.add_argument("mode", choices=["isolated", "native"])
    args = parser.parse_args()
    store = Store()
    if args.action == "run-service":
        launch(store, args.id, args.mode)
        return
    if args.action == "list":
        for obj in store.entries():
            print(obj["id"], obj["version"], obj["mode"])
        return
    if args.action == "install":
        require_root()
        obj = store.install(args.bundle, args.trust_root)
        print(obj["id"], "installed; disabled and stopped")
        return
    obj = store.get(args.id)
    if args.action == "inspect":
        print(json.dumps(obj, indent=2))
    elif args.action == "status":
        print(json.dumps(unit_state(obj), indent=2))
    elif args.action == "logs":
        run(["/usr/bin/journalctl", "--no-pager", "-n", "100", "-u", unit(obj)])
    elif args.action == "remove":
        require_root()
        store.remove(args.id)
        print("Module files removed; DEBs and persistent service data retained.")
    else:
        require_root()
        with store.lock():
            obj = store.get(args.id)
            if args.action in ("start", "restart"):
                check(not safe_mode(), "runtime suppressed in safe mode")
            if args.action == "enable":
                ctl("enable", unit(obj))
                print("Enabled for normal boot; use runtime start to launch now.")
            elif args.action == "disable":
                ctl("disable", "--now", unit(obj))
            else:
                ctl(args.action, unit(obj))


if __name__ == "__main__":
    try:
        main()
    except (Error, OSError, ValueError, RuntimeError, zipfile.BadZipFile,
            subprocess.CalledProcessError) as exc:
        print("lunara-runtime:", exc, file=sys.stderr)
        sys.exit(1)
