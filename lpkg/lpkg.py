#!/usr/bin/python3
"""Lunara package and module manager, v0.1."""
import argparse
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import urllib.request

REGISTRY = Path("/usr/share/lunara/modules/registry.json")
STATE = Path("/var/lib/lpkg")
MAX_BYTES = 256 * 1024
ID = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
PACKAGE = re.compile(r"[a-z0-9][a-z0-9+.-]{1,127}")
APT = "/usr/bin/apt-get"
CACHE = "/usr/bin/apt-cache"
DPKG = "/usr/bin/dpkg-query"


class Error(Exception):
    pass


def require(condition, message):
    if not condition:
        raise Error(message)


def strict_json(data):
    require(len(data) <= MAX_BYTES, "JSON exceeds size limit")
    def pairs(items):
        result = {}
        for key, value in items:
            require(key not in result, "duplicate JSON key: " + key)
            result[key] = value
        return result
    return json.loads(data, object_pairs_hook=pairs)


def names(items, pattern, field):
    require(isinstance(items, list) and len(items) <= 512,
            "invalid " + field)
    require(all(isinstance(x, str) and pattern.fullmatch(x) for x in items),
            "invalid identifier in " + field)
    require(len(set(items)) == len(items), "duplicate in " + field)
    return items


def manifest(obj):
    require(isinstance(obj, dict), "manifest must be an object")
    allowed = {"schema", "id", "name", "version", "description", "packages",
               "requires", "conflicts"}
    require(set(obj) == allowed, "unexpected or missing manifest fields")
    require(type(obj["schema"]) is int and obj["schema"] == 1, "unsupported schema")
    require(isinstance(obj["id"], str) and ID.fullmatch(obj["id"]), "invalid module id")
    for field in ("name", "description", "version"):
        value = obj[field]
        require(isinstance(value, str) and 0 < len(value) <= 512
                and value.isprintable(), "invalid " + field)
    require(re.fullmatch(r"[0-9][0-9A-Za-z.+-]{0,63}", obj["version"]),
            "invalid module version")
    names(obj["packages"], PACKAGE, "packages")
    names(obj["requires"], ID, "requires")
    names(obj["conflicts"], ID, "conflicts")
    require(obj["id"] not in obj["requires"] + obj["conflicts"], "self-reference")
    return obj


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise Error("registry manifest redirects are forbidden")


class Registry:
    def __init__(self, path=REGISTRY):
        self.data = strict_json(path.read_bytes())
        require(isinstance(self.data, dict) and set(self.data) == {"schema", "modules", "profiles"}
                and type(self.data["schema"]) is int and self.data["schema"] == 1, "bad registry schema")
        self.entries = self.data["modules"]
        self.profiles = self.data["profiles"]
        require(isinstance(self.entries, dict) and isinstance(self.profiles, dict), "bad registry")
        for key, entry in self.entries.items():
            require(ID.fullmatch(key) and isinstance(entry, dict), "bad registry entry")
            require(entry.get("channel") in ("official", "community")
                    and type(entry.get("protected")) is bool, "bad entry metadata")
            if "manifest" in entry:
                require(set(entry) == {"channel", "protected", "manifest"}, "bad local entry")
                require(manifest(entry["manifest"])["id"] == key, "manifest id mismatch")
            else:
                require(set(entry) == {"channel", "protected", "repository", "commit", "sha256"},
                        "bad remote entry")
                require(isinstance(entry["repository"], str)
                        and re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", entry["repository"])
                        and entry["repository"].split("/")[1] not in (".", ".."),
                        "invalid GitHub repository")
                for field, size in (("commit", 40), ("sha256", 64)):
                    require(isinstance(entry[field], str)
                            and re.fullmatch("[0-9a-f]{%d}" % size, entry[field]),
                            "invalid " + field)
                require(not entry["protected"], "remote modules cannot be protected")
        for profile, items in self.profiles.items():
            require(ID.fullmatch(profile), "invalid profile name")
            names(items, ID, "profile")
            require(set(items) <= self.entries.keys(), "unknown profile module")

    def get(self, key):
        require(key in self.entries, "unknown module: " + key)
        entry = self.entries[key]
        if "manifest" in entry:
            obj = entry["manifest"]
        else:
            url = ("https://raw.githubusercontent.com/" + entry["repository"]
                   + "/" + entry["commit"] + "/module.json")
            opener = urllib.request.build_opener(NoRedirect())
            with opener.open(url, timeout=15) as response:
                data = response.read(MAX_BYTES + 1)
            require(len(data) <= MAX_BYTES, "remote manifest too large")
            require(hashlib.sha256(data).hexdigest() == entry["sha256"],
                    "remote manifest digest mismatch")
            obj = strict_json(data)
        require(manifest(obj)["id"] == key, "manifest id mismatch")
        return {"manifest": obj, "protected": entry["protected"],
                "channel": entry["channel"]}


def resolve(registry, state, requested):
    selected, visiting = {}, set()
    def visit(key):
        require(key not in visiting, "module dependency cycle: " + key)
        if key in selected:
            return
        visiting.add(key)
        # Existing module versions remain pinned until explicitly removed.
        entry = state[key] if key in state else registry.get(key)
        for dep in entry["manifest"]["requires"]:
            visit(dep)
        visiting.remove(key)
        selected[key] = entry
    for key in requested:
        visit(key)
    combined = state | selected
    for key, entry in combined.items():
        for other in entry["manifest"]["conflicts"]:
            require(other not in combined, "module conflict: " + key + " / " + other)
    return selected


def packages(entries):
    return sorted({p for e in entries.values() for p in e["manifest"]["packages"]})


def run(args, capture=False):
    return subprocess.run(args, check=True, text=True,
                          stdout=subprocess.PIPE if capture else None).stdout


def apt_names():
    return set(run([CACHE, "pkgnames"], capture=True).splitlines())


def exact_packages(items):
    names(items, PACKAGE, "packages")
    unknown = set(items) - apt_names()
    require(not unknown, "unknown exact APT package(s); run lpkg update: " + ", ".join(sorted(unknown)))


def installed(package):
    result = subprocess.run([DPKG, "-W", "-f=$" + "{db:Status-Status}", package],
                            text=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    return result.returncode == 0 and result.stdout == "installed"


def apt_install(items, simulate=False, yes=False):
    if not items:
        return
    exact_packages(items)
    args = [APT]
    if simulate:
        args.append("-s")
    if yes:
        args.append("-y")
    # Module installation must never silently remove other packages.
    run(args + ["--no-remove", "install", "--"] + items)


def root():
    require(os.geteuid() == 0, "root required; use sudo lpkg")


class State:
    def __init__(self, directory=STATE):
        self.directory = directory
        self.path = directory / "modules.json"

    def read(self):
        if not self.path.exists():
            return {}
        obj = strict_json(self.path.read_bytes())
        require(isinstance(obj, dict) and set(obj) == {"schema", "modules"}
                and obj["schema"] == 1 and isinstance(obj["modules"], dict), "invalid state")
        for key, entry in obj["modules"].items():
            require(isinstance(entry, dict) and set(entry) == {"manifest", "channel", "protected"}
                    and entry["channel"] in ("official", "community")
                    and type(entry["protected"]) is bool, "invalid state entry")
            require(manifest(entry["manifest"])["id"] == key, "state id mismatch")
        return obj["modules"]

    @contextlib.contextmanager
    def lock(self):
        self.directory.mkdir(mode=0o755, parents=True, exist_ok=True)
        with (self.directory / "lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield

    def write(self, entries):
        data = (json.dumps({"schema": 1, "modules": entries}, indent=2, sort_keys=True) + "\n").encode()
        require(len(data) <= MAX_BYTES, "module state exceeds size limit")
        fd, path = tempfile.mkstemp(dir=self.directory)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fchmod(stream.fileno(), 0o644)
                os.fsync(stream.fileno())
            os.replace(path, self.path)
        finally:
            if os.path.exists(path):
                os.unlink(path)


def remove_module(state, key):
    require(key in state, "module is not registered: " + key)
    require(not state[key]["protected"], "protected system module: " + key)
    dependents = [k for k, e in state.items() if key in e["manifest"]["requires"]]
    require(not dependents, "required by: " + ", ".join(dependents))
    return {k: v for k, v in state.items() if k != key}


def module_install(registry, store, requested, simulate=False, yes=False, adopt=False):
    if simulate:
        chosen = resolve(registry, store.read(), requested)
        print("Modules:", ", ".join(chosen), flush=True)
        apt_install(packages(chosen), simulate=True)
        return
    root()
    with store.lock():
        state = store.read()
        chosen = resolve(registry, state, requested)
        wanted = packages(chosen)
        # Reject oversized state before invoking APT.
        proposed = state | chosen
        require(len((json.dumps({"schema": 1, "modules": proposed}, indent=2, sort_keys=True) + "\n").encode())
                <= MAX_BYTES, "module state exceeds size limit")
        print("Modules:", ", ".join(chosen), flush=True)
        if not adopt:
            apt_install(wanted, yes=yes)
        missing = [p for p in wanted if not installed(p)]
        require(not missing, "packages missing after operation: " + ", ".join(missing))
        store.write(proposed)


def parser():
    p = argparse.ArgumentParser(prog="lpkg")
    p.add_argument("--version", action="version", version="lpkg 0.4.0")
    top = p.add_subparsers(dest="command", required=True)
    for command in ("install", "remove"):
        sub = top.add_parser(command)
        sub.add_argument("packages", nargs="+")
        sub.add_argument("-y", "--yes", action="store_true")
    for command in ("update", "upgrade", "list"):
        top.add_parser(command)
    for command in ("search", "info"):
        top.add_parser(command).add_argument("query")
    top.add_parser("runtime", help="manage self-contained service modules")
    top.add_parser("extension", help="manage explicitly trusted systemd extensions")
    module = top.add_parser("module").add_subparsers(dest="action", required=True)
    for action in ("list", "status"):
        module.add_parser(action)
    for action in ("info", "plan", "install", "remove"):
        sub = module.add_parser(action)
        sub.add_argument("id", nargs="+" if action in ("plan", "install") else None)
        if action == "install":
            sub.add_argument("-y", "--yes", action="store_true")
    profile = top.add_parser("profile").add_subparsers(dest="action", required=True)
    profile.add_parser("list")
    for action in ("show", "plan", "install", "adopt"):
        sub = profile.add_parser(action)
        sub.add_argument("id")
        if action == "install":
            sub.add_argument("-y", "--yes", action="store_true")
    return p


def main():
    if sys.argv[1:2] == ["runtime"] or sys.argv[1:3] == ["module", "runtime"]:
        skip = 3 if sys.argv[1] == "module" else 2
        local = Path(__file__).with_name("runtime.py")
        engine = local if local.is_file() else Path("/usr/lib/lunara/runtime.py")
        os.execv("/usr/bin/python3", ["/usr/bin/python3", str(engine)] + sys.argv[skip:])
    if sys.argv[1:2] == ["extension"]:
        local = Path(__file__).with_name("extensions.py")
        engine = local if local.is_file() else Path("/usr/lib/lunara/extensions.py")
        os.execv("/usr/bin/python3", ["/usr/bin/python3", str(engine)] + sys.argv[2:])
    args = parser().parse_args()
    store = State()
    if args.command in ("install", "remove", "update", "upgrade"):
        root()
        with store.lock():
            if args.command in ("install", "remove"):
                if args.command == "install":
                    apt_install(args.packages, yes=args.yes)
                else:
                    exact_packages(args.packages)
                    protected = packages({k: e for k, e in store.read().items() if e["protected"]})
                    require(not set(protected).intersection(args.packages), "cannot remove a protected module package")
                    run([APT] + (["-y"] if args.yes else []) + ["remove", "--"] + args.packages)
            else:
                run([APT, args.command])
    elif args.command == "list":
        run([DPKG, "-W"])
    elif args.command == "search":
        run([CACHE, "search", "--", args.query])
    elif args.command == "info":
        exact_packages([args.query])
        run([CACHE, "show", "--", args.query])
    else:
        registry = Registry()
        if args.command == "profile":
            if args.action == "list":
                print("\n".join(sorted(registry.profiles)))
                return
            require(args.id in registry.profiles, "unknown profile: " + args.id)
            requested = registry.profiles[args.id]
            if args.action == "show":
                print("\n".join(resolve(registry, {}, requested)))
            else:
                module_install(registry, store, requested, simulate=args.action == "plan",
                               yes=getattr(args, "yes", False), adopt=args.action == "adopt")
        elif args.action == "list":
            state = store.read()
            for key in sorted(registry.entries.keys() | state.keys()):
                entry = registry.entries[key] if key in registry.entries else state[key]
                print(key, entry["channel"], "registered" if key in state else "available")
        elif args.action == "status":
            for key, entry in sorted(store.read().items()):
                missing = [p for p in entry["manifest"]["packages"] if not installed(p)]
                print(key, "missing: " + ", ".join(missing) if missing else "installed")
        elif args.action == "info":
            state = store.read()
            entry = state[args.id] if args.id in state else registry.get(args.id)
            print(json.dumps(entry, indent=2))
        elif args.action in ("plan", "install"):
            module_install(registry, store, args.id, simulate=args.action == "plan",
                           yes=getattr(args, "yes", False))
        elif args.action == "remove":
            root()
            with store.lock():
                store.write(remove_module(store.read(), args.id))
            print("Module unregistered; all DEB packages retained.")


if __name__ == "__main__":
    try:
        main()
    except (Error, OSError, ValueError, subprocess.CalledProcessError) as exc:
        print("lpkg:", exc, file=sys.stderr)
        sys.exit(1)
