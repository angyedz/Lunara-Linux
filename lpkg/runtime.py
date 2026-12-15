#!/usr/bin/python3
"""Lunara Module Runtime: local, reviewed service bundles."""
import argparse
import contextlib
import ctypes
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
UNIT_ROOT = Path("/etc/systemd/system")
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
    check(isinstance(obj, dict) and set(obj) - {"requires", "conflicts", "permissions", "package_versions"} == {
        "schema", "kind", "id", "name", "version", "mode", "entrypoint", "packages"
    }, "unexpected or missing runtime manifest fields")
    check(type(obj["schema"]) is int and obj["schema"] == 1
          and obj["kind"] == "runtime-module", "unsupported runtime schema")
    module_id(obj["id"])
    for key in ("name", "version"):
        check(isinstance(obj[key], str) and 0 < len(obj[key]) <= 128
              and obj[key].isprintable(), "invalid " + key)
    check(obj["mode"] in ("isolated", "hybrid", "native"), "unsupported runtime mode")
    permissions = obj.get("permissions", [])
    check(isinstance(permissions, list), "invalid permissions")
    check(permissions == (["network"] if obj["mode"] == "hybrid" else []),
          "hybrid requires exactly the network permission; other modes take none")
    path = relative_path(obj["entrypoint"])
    check(len(path.parts) >= 2 and path.parts[0] == "bin", "entrypoint must be under bin/")
    packages = obj["packages"]
    check(isinstance(packages, list) and len(packages) <= 128
          and all(isinstance(p, str) and PACKAGE.fullmatch(p) for p in packages),
          "invalid DEB dependency list")
    check(len(set(packages)) == len(packages), "duplicate DEB dependency")
    versions = obj.get("package_versions", {})
    check(isinstance(versions, dict) and set(versions) <= set(packages),
          "version constraints must reference listed packages")
    for bounds in versions.values():
        check(isinstance(bounds, dict) and bounds and set(bounds) <= {"min", "before"},
              "invalid DEB version bounds")
        for version in bounds.values():
            check(isinstance(version, str) and re.fullmatch(r"[0-9][A-Za-z0-9.+:~\-]{0,127}", version),
                  "invalid Debian version")
            check(run(["/usr/bin/dpkg", "--validate-version", version],
                      check_exit=False).returncode == 0, "invalid Debian version")
        if "min" in bounds and "before" in bounds:
            check(compare_versions(bounds["min"], "lt", bounds["before"]), "empty DEB version range")
    for field in ("requires", "conflicts"):
        values = obj.get(field, [])
        check(isinstance(values, list) and len(values) <= 64
              and all(isinstance(x, str) and ID.fullmatch(x) for x in values),
              "invalid module " + field)
        check(len(set(values)) == len(values) and obj["id"] not in values,
              "duplicate or self reference in " + field)
    check(not set(obj.get("requires", [])) & set(obj.get("conflicts", [])),
          "dependency also declared as conflict")
    return obj


def read_manifest(path):
    with path.open("rb") as stream:
        return validate(json_load(stream.read(MAX_MANIFEST + 1)))


def settings_descriptor(path):
    if not path.exists():
        return None
    info = path.lstat()
    check(stat.S_ISREG(info.st_mode) and not info.st_mode & 0o022,
                  "settings descriptor must be a regular, non-writable file")
    with path.open("rb") as stream:
        obj = json_load(stream.read(MAX_MANIFEST + 1))
    return validate_settings(obj)


def validate_settings(obj):
    check(isinstance(obj, dict) and set(obj) == {"schema", "title", "description"}
                  and type(obj["schema"]) is int and obj["schema"] == 1,
                  "invalid Settings integration schema")
    for field, limit in (("title", 80), ("description", 240)):
        value = obj[field]
        check(isinstance(value, str) and 0 < len(value) <= limit
                      and value.isprintable(), "invalid Settings " + field)
    return obj


def mkdir_code(path):
    """Create readable code directories without altering existing directories."""
    try:
        path.mkdir(mode=0o700)
    except FileNotFoundError:
        mkdir_code(path.parent)
        mkdir_code(path)
    except FileExistsError:
        if not path.is_dir():
            raise
    else:
        # The installed code is read-only to DynamicUser, even if the
        # administrator installs it with a restrictive umask.
        path.chmod(0o755)


def bundle_members(archive):
    items = archive.infolist()
    check(0 < len(items) <= 512, "invalid file count")
    check(sum(item.file_size for item in items) <= MAX_TOTAL, "bundle too large")
    members = {}
    for item in items:
        check(not item.flag_bits & 1, "encrypted archives unsupported")
        path = relative_path(item.filename)
        check(path not in members, "duplicate bundle path")
        check(not item.is_dir() and stat.S_IFMT(item.external_attr >> 16)
              in (0, stat.S_IFREG), "only regular files allowed")
        check(0 <= item.file_size <= MAX_FILE, "file too large")
        check(str(path) == "module.json" or
              (len(path.parts) >= 2 and path.parts[0] in DIRS),
              "unsupported bundle path: " + str(path))
        members[path] = item
    check(PurePosixPath("module.json") in members, "missing module.json")
    check(not any(parent in members for path in members for parent in path.parents),
          "bundle file conflicts with a parent directory")
    return members


def unpack(bundle, target):
    """Extract only bounded, regular files. Never trust archive permissions."""
    with zipfile.ZipFile(bundle) as archive:
        for path, item in bundle_members(archive).items():
            destination = target / path
            mkdir_code(destination.parent)
            with archive.open(item) as source, destination.open("xb") as out:
                data = source.read(MAX_FILE + 1)
                check(len(data) == item.file_size and len(data) <= MAX_FILE, "invalid file size")
                out.write(data)
            destination.chmod(0o644)
        manifest = read_manifest(target / "module.json")
        settings_descriptor(target / "config/settings.json")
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


def compare_versions(left, operation, right):
    result = run(["/usr/bin/dpkg", "--compare-versions", left, operation, right],
                 check_exit=False)
    check(result.returncode in (0, 1), "could not compare Debian versions")
    return result.returncode == 0


def installed_version(package):
    result = run(["/usr/bin/dpkg-query", "-W", "-f=${db:Status-Status} ${Version}", "--", package],
                 capture=True, check_exit=False)
    fields = result.stdout.split()
    return fields[1] if result.returncode == 0 and len(fields) == 2 and fields[0] == "installed" else None


def compatible(manifest, package, version):
    if version is None:
        return False
    bounds = manifest.get("package_versions", {}).get(package, {})
    return (("min" not in bounds or compare_versions(version, "ge", bounds["min"]))
            and ("before" not in bounds or compare_versions(version, "lt", bounds["before"])))


def missing_packages(manifest):
    return [p for p in manifest["packages"] if not compatible(manifest, p, installed_version(p))]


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


def validate_graph(entries):
    """Check all installed modules, including reverse conflicts."""
    visiting, done = set(), set()
    def visit(key):
        check(key not in visiting, "runtime dependency cycle: " + key)
        if key in done:
            return
        visiting.add(key)
        for dep in entries[key].get("requires", []):
            check(dep in entries, "missing runtime dependency: " + dep)
            visit(dep)
        for other in entries[key].get("conflicts", []):
            check(other not in entries, "runtime module conflict: " + key + " / " + other)
        visiting.remove(key)
        done.add(key)
    for key in entries:
        visit(key)


def exchange(a, b):
    """Linux atomic directory exchange; fail without changing code if unsupported."""
    libc = ctypes.CDLL(None, use_errno=True)
    fn = libc.renameat2
    fn.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    fn.restype = ctypes.c_int
    if fn(-100, os.fsencode(a), -100, os.fsencode(b), 2) != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error))


class Store:
    def __init__(self, directory=ROOT, unit_root=UNIT_ROOT):
        self.directory = directory
        self.unit_root = unit_root

    def graph(self):
        return {obj["id"]: obj for obj in self.entries()}

    def dropin(self, obj):
        return self.unit_root / (unit(obj) + ".d") / "50-lunara-runtime-dependencies.conf"

    def write_dependencies(self, obj, graph):
        deps = [unit(graph[key]) for key in obj.get("requires", [])]
        if not deps:
            return
        path = self.dropin(obj)
        path.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
        with path.open("x", encoding="utf-8") as stream:
            stream.write("# Managed by Lunara Module Runtime\n[Unit]\n"
                         + "BindsTo=" + " ".join(deps) + "\n"
                         + "After=" + " ".join(deps) + "\n")

    def remove_dependencies(self, obj):
        path = self.dropin(obj)
        if path.exists():
            path.unlink()
            if not any(path.parent.iterdir()):
                path.parent.rmdir()

    def dependents(self, key):
        return [obj for obj in self.entries() if key in obj.get("requires", [])]

    def assert_quiescent(self, obj):
        status = unit_state(obj)
        check(status.get("ActiveState") in ("inactive", "failed"),
              "stop module before modifying it")
        check(status.get("UnitFileState") == "disabled",
              "disable module before modifying it")

    @contextlib.contextmanager
    def lock(self):
        mkdir_code(self.directory)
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

    def install(self, bundle, trust_root=False, allow_network=False):
        with self.lock():
            temp = Path(tempfile.mkdtemp(prefix=".import-", dir=self.directory))
            try:
                obj = unpack(bundle, temp)
                check(obj["mode"] != "hybrid" or allow_network,
                      "hybrid modules require explicit --allow-network")
                check(obj["mode"] != "native" or trust_root,
                      "native modules run as root; explicit --trust-root required")
                destination = self.directory / obj["id"]
                check(not destination.exists(), "module already installed")
                check(not self.previous_path(obj["id"]).exists(), "orphan previous version; administrator review required")
                missing = missing_packages(obj)
                check(not missing, "install DEBs separately via lpkg: " + ", ".join(missing))
                graph = self.graph()
                graph[obj["id"]] = obj
                validate_graph(graph)
                check(not self.dropin(obj).exists(), "existing managed dependency file")
                temp.chmod(0o755)
                temp.rename(destination)
                try:
                    self.write_dependencies(obj, graph)
                    if obj.get("requires"):
                        ctl("daemon-reload")
                except Exception:
                    self.remove_dependencies(obj)
                    shutil.rmtree(destination)
                    raise
                return obj
            finally:
                if temp.exists():
                    shutil.rmtree(temp)

    def previous_path(self, key):
        return self.directory / (".previous-" + module_id(key))

    def previous(self, key):
        current = self.get(key)
        path = self.previous_path(key) / "module.json"
        check(path.is_file(), "no previous version retained: " + key)
        obj = read_manifest(path)
        self.check_same_policy(current, obj)
        return obj

    @staticmethod
    def check_same_policy(previous, obj):
        check(previous["id"] == obj["id"], "module ID changed")
        check(previous["mode"] == obj["mode"], "mode change requires reinstall")
        for field in ("requires", "conflicts", "permissions"):
            check(set(obj.get(field, [])) == set(previous.get(field, [])),
                  field + " change requires reinstall")

    def rollback(self, key, trust_root=False, allow_network=False):
        with self.lock():
            current = self.get(key)
            previous = self.previous(key)
            check(previous["mode"] != "native" or trust_root,
                  "native rollback requires --trust-root")
            check(previous["mode"] != "hybrid" or allow_network,
                  "hybrid rollback requires --allow-network")
            self.assert_quiescent(current)
            for dependent in self.dependents(key):
                self.assert_quiescent(dependent)
            missing = missing_packages(previous)
            check(not missing, "previous version requires DEBs: " + ", ".join(missing))
            exchange(self.previous_path(key), self.directory / key)
            return previous

    def upgrade(self, bundle, trust_root=False, allow_network=False, *, expected=None):
        with self.lock():
            temp = Path(tempfile.mkdtemp(prefix=".upgrade-", dir=self.directory))
            try:
                obj = unpack(bundle, temp)
                if expected is not None:
                    key, old_version, new_version = expected
                    check((obj["id"], obj["version"]) == (key, new_version),
                          "signed catalog does not match bundle identity")
                previous = self.get(obj["id"])
                if expected is not None:
                    check(previous["version"] == old_version
                          and compare_versions(obj["version"], "gt", previous["version"]),
                          "installed version changed or OTA would downgrade")
                check(obj["mode"] == previous["mode"], "mode change requires reinstall")
                check(obj["mode"] != "hybrid" or allow_network,
                      "hybrid modules require explicit --allow-network")
                check(obj["mode"] != "native" or trust_root,
                      "native modules require explicit --trust-root")
                self.check_same_policy(previous, obj)
                check(obj["version"] != previous["version"], "version is unchanged")
                self.assert_quiescent(previous)
                for dependent in self.dependents(obj["id"]):
                    self.assert_quiescent(dependent)
                missing = missing_packages(obj)
                check(not missing, "install DEBs separately via lpkg: " + ", ".join(missing))
                temp.chmod(0o755)
                current = self.directory / obj["id"]
                backup = self.previous_path(obj["id"])
                exchange(temp, current)
                try:
                    if backup.exists():
                        exchange(temp, backup)
                    else:
                        temp.rename(backup)
                except OSError:
                    exchange(temp, current)
                    raise
                return obj
            finally:
                if temp.exists():
                    shutil.rmtree(temp)

    def remove(self, key):
        with self.lock():
            obj = self.get(key)
            self.assert_quiescent(obj)
            users = self.dependents(key)
            check(not users, "required by: " + ", ".join(x["id"] for x in users))
            self.remove_dependencies(obj)
            if obj.get("requires"):
                try:
                    ctl("daemon-reload")
                except Exception:
                    self.write_dependencies(obj, self.graph())
                    raise
            shutil.rmtree(self.directory / key)
            if self.previous_path(key).exists():
                shutil.rmtree(self.previous_path(key))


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
    check(os.geteuid() == 0, "root required; use sudo lpkg module")


def doctor(store, key=None):
    """Report local boot policy and (optionally) one installed module."""
    recovery = safe_mode()
    report = {
        "schema": 1,
        "recovery_mode": recovery,
        "module_launch_blocked_by_recovery": recovery,
        "ota_apply_blocked_by_recovery": recovery,
        "settings_cards_hidden_by_recovery": recovery,
    }
    if key is not None:
        obj = store.get(key)
        packages = []
        for package in obj["packages"]:
            version = installed_version(package)
            packages.append({
                "name": package,
                "installed_version": version,
                "required": obj.get("package_versions", {}).get(package, {}),
                "status": ("missing" if version is None else
                           "ok" if compatible(obj, package, version) else "incompatible"),
            })
        report["module"] = {
            "id": obj["id"],
            "version": obj["version"],
            "mode": obj["mode"],
            "previous_version": (store.previous(key)["version"]
                                 if store.previous_path(key).exists() else None),
            "packages": packages,
        }
    return report


def print_doctor(report):
    if report["recovery_mode"]:
        print("Boot policy: recovery (lunara.modules=off)")
        print("Module launch and OTA apply are blocked; module Settings cards are hidden.")
    else:
        print("Boot policy: normal (no module recovery override).")
    print("Read-only checks; module services and the OTA server were not contacted.")
    if "module" not in report:
        return
    obj = report["module"]
    print(f'Module: {obj["id"]} {obj["version"]} ({obj["mode"]})')
    print("Retained previous version:", obj["previous_version"] or "none")
    for package in obj["packages"]:
        installed = package["installed_version"] or "not installed"
        constraints = package["required"]
        bounds = []
        if "min" in constraints:
            bounds.append(">= " + constraints["min"])
        if "before" in constraints:
            bounds.append("< " + constraints["before"])
        requirement = ", requires " + " and ".join(bounds) if bounds else ""
        print(f'  {package["name"]}: {installed} ({package["status"]}{requirement})')


def main():
    parser = argparse.ArgumentParser(prog="lpkg module")
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("list")
    sub.add_parser("settings-json", help="read-only application integration API")
    review = sub.add_parser("review", help="inspect a local bundle without trusting or installing it")
    review.add_argument("bundle", type=Path)
    review.add_argument("--json", action="store_true", help="emit a versioned JSON report")
    catalog = sub.add_parser("catalog", help="discover projects in a local module catalog")
    catalog.add_argument("id", nargs="?", help="optional exact project ID")
    catalog.add_argument("--channel", choices=("official", "community"))
    catalog.add_argument("--file", type=Path, help="read a separate local catalog JSON file")
    catalog.add_argument("--json", action="store_true", help="emit a versioned JSON report")
    diagnostics = sub.add_parser("doctor", help="inspect current boot policy and local module metadata")
    diagnostics.add_argument("id", nargs="?", help="optional installed module ID")
    diagnostics.add_argument("--json", action="store_true", help="output a versioned JSON report")
    ota = sub.add_parser("ota", help="signed updates for an existing module")
    ota_sub = ota.add_subparsers(dest="ota_action", required=True)
    ota_sub.add_parser("check")
    apply = ota_sub.add_parser("apply")
    apply.add_argument("id", nargs="?")
    apply.add_argument("--automatic", action="store_true")
    for action in ("install", "upgrade"):
        imp = sub.add_parser(action, help=action + " a reviewed local .lmod ZIP bundle")
        imp.add_argument("bundle", type=Path)
        imp.add_argument("--trust-code", action="store_true", required=True)
        imp.add_argument("--trust-root", action="store_true")
        imp.add_argument("--allow-network", action="store_true")
    rollback = sub.add_parser("rollback")
    rollback.add_argument("id")
    rollback.add_argument("--trust-root", action="store_true")
    rollback.add_argument("--allow-network", action="store_true")
    sub.add_parser("history").add_argument("id")
    for action in ("inspect", "enable", "disable", "start", "stop", "restart", "status", "logs", "remove"):
        sub.add_parser(action).add_argument("id")
    runner = sub.add_parser("run-service", help=argparse.SUPPRESS)
    runner.add_argument("id")
    runner.add_argument("mode", choices=["isolated", "hybrid", "native"])
    args = parser.parse_args()
    if args.action == "review":
        sys.modules.setdefault("runtime", sys.modules[__name__])
        from module_review import show
        show(args)
        return
    if args.action == "catalog":
        from module_catalog import show
        show(args)
        return
    store = Store()
    if args.action == "doctor":
        report = doctor(store, args.id)
        if args.json:
            print(json.dumps(report, indent=2))
        else:
            print_doctor(report)
        return
    if args.action == "run-service":
        launch(store, args.id, args.mode)
        return
    if args.action == "settings-json":
        sys.modules.setdefault("runtime", sys.modules[__name__])
        from module_api import settings
        print(json.dumps(settings(store), ensure_ascii=False))
        return
    if args.action == "ota":
        sys.modules.setdefault("runtime", sys.modules[__name__])
        from ota import Error as OTAError, execute
        try:
            execute(store, args)
        except OTAError as exc:
            raise Error(str(exc)) from exc
        return
    if args.action == "list":
        for obj in store.entries():
            print(obj["id"], obj["version"], obj["mode"])
        return
    if args.action in ("install", "upgrade"):
        require_root()
        operation = store.install if args.action == "install" else store.upgrade
        obj = operation(args.bundle, args.trust_root, args.allow_network)
        print(obj["id"], obj["version"], args.action + " complete; disabled and stopped")
        return
    obj = store.get(args.id)
    if args.action == "rollback":
        require_root()
        obj = store.rollback(args.id, args.trust_root, args.allow_network)
        print(obj["id"], obj["version"], "rollback complete; disabled and stopped")
    elif args.action == "history":
        print("current", obj["version"])
        if store.previous_path(args.id).exists():
            print("previous", store.previous(args.id)["version"])
    elif args.action == "inspect":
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
                for dependent in store.dependents(obj["id"]):
                    status = unit_state(dependent)
                    check(status.get("UnitFileState") == "disabled",
                          "disable dependent first: " + dependent["id"])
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
