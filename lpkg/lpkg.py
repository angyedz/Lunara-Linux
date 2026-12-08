#!/usr/bin/python3
"""Lunara package manager and independent extension platform."""
import argparse
import contextlib
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import sys

PROFILES = Path("/usr/share/lunara/profiles.json")
STATE = Path("/var/lib/lpkg")
PACKAGE = re.compile(r"[a-z0-9][a-z0-9+.-]{1,127}")
APT = "/usr/bin/apt-get"
CACHE = "/usr/bin/apt-cache"
DPKG = "/usr/bin/dpkg-query"


class Error(Exception):
    pass


def require(condition, message):
    if not condition:
        raise Error(message)


def run(args, capture=False):
    return subprocess.run(args, check=True, text=True,
                          stdout=subprocess.PIPE if capture else None).stdout


def package_names(items):
    require(isinstance(items, list) and len(items) <= 512,
            "invalid package list")
    require(all(isinstance(x, str) and PACKAGE.fullmatch(x) for x in items),
            "invalid package name")
    require(len(set(items)) == len(items), "duplicate package name")
    return items


def exact_packages(items):
    package_names(items)
    known = set(run([CACHE, "pkgnames"], capture=True).splitlines())
    unknown = set(items) - known
    require(not unknown, "unknown exact APT package(s); run lpkg update: " +
            ", ".join(sorted(unknown)))


def installed(package):
    result = subprocess.run([DPKG, "-W", "-f=$" + "{db:Status-Status}", package],
                            text=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    return result.returncode == 0 and result.stdout == "installed"


def apt_apply(args):
    local = Path(__file__).with_name("runtime.py")
    if not local.is_file():
        sys.path.insert(0, "/usr/lib/lunara")
    elif str(local.parent) not in sys.path:
        sys.path.insert(0, str(local.parent))
    import runtime
    from apt_guard import check_plan
    store = runtime.Store()
    try:
        with store.lock():
            check_plan(args, store.entries())
            run(args)
    except runtime.Error as exc:
        raise Error(str(exc)) from exc


def apt_install(items, simulate=False, yes=False, only_upgrade=False):
    if not items:
        return
    exact_packages(items)
    if only_upgrade:
        missing = [p for p in items if not installed(p)]
        require(not missing, "not installed: " + ", ".join(missing))
    args = [APT]
    if simulate:
        args.append("-s")
    if yes:
        args.append("-y")
    if only_upgrade:
        args.append("--only-upgrade")
    (run if simulate else apt_apply)(args + ["--no-remove", "install", "--"] + items)


def require_root():
    require(os.geteuid() == 0, "root required; use sudo lpkg")


@contextlib.contextmanager
def package_lock(directory=STATE):
    directory.mkdir(mode=0o755, parents=True, exist_ok=True)
    with (directory / "lock").open("a") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        yield


def profiles(path=PROFILES):
    with path.open("rb") as stream:
        raw = stream.read(65537)
    require(len(raw) <= 65536, "profile catalog too large")
    obj = json.loads(raw)
    require(isinstance(obj, dict) and set(obj) == {"schema", "profiles"}
            and type(obj["schema"]) is int and obj["schema"] == 1
            and isinstance(obj["profiles"], dict), "invalid profile catalog")
    for name, items in obj["profiles"].items():
        require(re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", name), "invalid profile name")
        package_names(items)
    return obj["profiles"]


def dispatch_engine(script, arguments):
    # Source checkout for developers, fixed installed location for the ISO.
    local = Path(__file__).with_name(script)
    engine = local if local.is_file() else Path("/usr/lib/lunara") / script
    os.execv("/usr/bin/python3", ["/usr/bin/python3", str(engine)] + arguments)


def parser():
    p = argparse.ArgumentParser(prog="lpkg")
    p.add_argument("--version", action="version", version="lpkg 0.6.0")
    top = p.add_subparsers(dest="command", required=True)
    for command in ("install", "remove", "upgrade"):
        sub = top.add_parser(command)
        sub.add_argument("packages", nargs="*" if command == "upgrade" else "+")
        sub.add_argument("-y", "--yes", action="store_true")
    for command in ("update", "list"):
        top.add_parser(command)
    for command in ("search", "info"):
        top.add_parser(command).add_argument("query")
    top.add_parser("module", help="manage independent .lmod extensions")
    top.add_parser("runtime", help="compatibility alias for module")
    top.add_parser("extension", help="manage explicitly trusted systemd drop-ins")
    profile = top.add_parser("profile", help="optional package selections, not modules").add_subparsers(
        dest="action", required=True)
    profile.add_parser("list")
    for action in ("show", "plan", "install"):
        sub = profile.add_parser(action)
        sub.add_argument("id")
        if action == "install":
            sub.add_argument("-y", "--yes", action="store_true")
    return p


def main():
    if sys.argv[1:2] in (["module"], ["runtime"]):
        skip = 3 if sys.argv[1:3] == ["module", "runtime"] else 2
        dispatch_engine("runtime.py", sys.argv[skip:])
    if sys.argv[1:2] == ["extension"]:
        dispatch_engine("extensions.py", sys.argv[2:])
    args = parser().parse_args()
    if args.command in ("install", "remove", "update", "upgrade"):
        require_root()
        with package_lock():
            if args.command == "install":
                apt_install(args.packages, yes=args.yes)
            elif args.command == "remove":
                exact_packages(args.packages)
                apt_apply([APT] + (["-y"] if args.yes else []) + ["remove", "--"] + args.packages)
            elif args.command == "upgrade" and args.packages:
                apt_install(args.packages, yes=args.yes, only_upgrade=True)
            else:
                execute = apt_apply if args.command == "upgrade" else run
                execute([APT] + (["-y"] if getattr(args, "yes", False) else []) + [args.command])
    elif args.command == "list":
        run([DPKG, "-W"])
    elif args.command == "search":
        run([CACHE, "search", "--", args.query])
    elif args.command == "info":
        exact_packages([args.query])
        run([CACHE, "show", "--", args.query])
    elif args.command == "profile":
        catalog = profiles()
        if args.action == "list":
            print("\n".join(sorted(catalog)))
            return
        require(args.id in catalog, "unknown package profile: " + args.id)
        items = catalog[args.id]
        if args.action == "show":
            print("\n".join(items))
        elif args.action == "plan":
            apt_install(items, simulate=True)
        else:
            require_root()
            with package_lock():
                apt_install(items, yes=args.yes)
            print("Packages installed; no module registration created.")


if __name__ == "__main__":
    try:
        main()
    except (Error, OSError, ValueError, subprocess.CalledProcessError) as exc:
        print("lpkg:", exc, file=sys.stderr)
        sys.exit(1)
