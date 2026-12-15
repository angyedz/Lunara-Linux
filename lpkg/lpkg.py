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
import textwrap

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


class InstallDisplay:
    """Style only the interactive APT install, not pipes or the module API."""
    def __init__(self):
        self.interactive = sys.stdin.isatty() and sys.stdout.isatty()
        self.color = self.interactive and os.environ.get("TERM", "") not in ("", "dumb") \
                     and "NO_COLOR" not in os.environ

    def phase(self, title):
        if self.interactive:
            marker = "\033[1;36m::\033[0m" if self.color else "::"
            print(f"{marker} {title}", flush=True)

    def format_apt(self, args):
        if not self.interactive:
            return args
        # APT still shows the real package list, asks once, and tracks dpkg.
        # Avoid TTY progress escapes when color is explicitly disabled.
        features = ["-o", "Dpkg::Progress-Fancy=" + ("1" if self.color else "0"),
                    "-o", "APT::Color=" + ("1" if self.color else "0")]
        return args[:1] + features + args[1:]


def apt_apply(args, local_deb=None):
    local = Path(__file__).with_name("runtime.py")
    if not local.is_file():
        sys.path.insert(0, "/usr/lib/lunara")
    elif str(local.parent) not in sys.path:
        sys.path.insert(0, str(local.parent))
    import runtime
    from apt_guard import check_plan
    install = "install" in args[1:args.index("--")] if "--" in args else False
    display = InstallDisplay() if install and "--only-upgrade" not in args else None
    store = runtime.Store()
    try:
        with store.lock():
            if display:
                display.phase("Preparing package transaction")
            if local_deb is not None:
                from local_deb import prepare
                args = prepare(args, store.entries(), local_deb)
            else:
                check_plan(args, store.entries())
            if display:
                display.phase("Package changes")
            run(display.format_apt(args) if display else args)
            if display:
                display.phase("Transaction complete")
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


def install_request(items, yes=False):
    if not any(item.endswith(".deb") and "/" in item for item in items):
        apt_install(items, yes=yes)
        return
    require(len(items) == 1, "install one local .deb at a time; APT resolves its dependencies")
    if not Path(__file__).with_name("local_deb.py").is_file():
        sys.path.insert(0, "/usr/lib/lunara")
    from local_deb import explicit_deb, runtime, stage
    require(explicit_deb(items[0]), "use an explicit local .deb path, e.g. ./app.deb")
    try:
        with stage(items[0], STATE) as local:
            apt_apply([APT] + (["-y"] if yes else [])
                      + ["--no-remove", "install", "--", str(local)], local_deb=local)
    except runtime.Error as exc:
        raise Error(str(exc)) from exc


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


ONBOARD_CHOICES = {
    "ready-to-use": "Ready to use",
    "build-my-system": "Let me build my system",
}


def onboarding_plan(catalog, choice):
    base = set(catalog.get("base", []))
    desktop = catalog.get("ready-to-use", [])
    custom = catalog.get("build-my-system", [])
    require(base and set(custom) == base and base <= set(desktop),
            "onboarding requires consistent base, ready-to-use and build-my-system profiles")
    return [package for package in desktop if package not in base] if choice == "ready-to-use" else custom


def onboard(choice=None):
    adjacent = Path(__file__).with_name("profiles.json")
    catalog = profiles(adjacent if Path(__file__).name == "lpkg.py" and adjacent.is_file() else PROFILES)
    print("Lunara Welcome")
    print("Review your options. Nothing is installed, removed, enabled or saved.")

    def show(profile):
        packages = onboarding_plan(catalog, profile)
        print(f"\n{ONBOARD_CHOICES[profile]}")
        if profile == "ready-to-use":
            print("A KDE desktop with a file manager, terminal, and networking tools.")
            print("The Desktop live preview already uses this selection.")
            print("Extra native packages compared with the base:")
        else:
            print("Start with the base selection and choose extra apps yourself.")
            print("This option does not remove a desktop or apps already installed.")
            print("Base native packages:")
        print(textwrap.fill(" ".join(packages), width=76, initial_indent="  ", subsequent_indent="  ",
                            break_on_hyphens=False, break_long_words=False))
        print(f"Inspect the full selection: lpkg profile show {profile}")
        print(f"Preview dependency changes separately: lpkg profile plan {profile}")
        print("LMR modules are optional and separate from both profiles.")

    if choice:
        show(choice)
        return
    print("\n  1. Ready to use   (KDE desktop)")
    print("  2. Let me build my system   (base + your choices)")
    if not sys.stdin.isatty():
        print("Run lpkg onboard ready-to-use or lpkg onboard build-my-system for details.")
        return
    while True:
        try:
            answer = input("\nReview 1 or 2, or press Enter to close: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if answer in ("", "q"):
            return
        if answer == "1":
            show("ready-to-use")
        elif answer == "2":
            show("build-my-system")
        else:
            print("Choose 1, 2, or Enter.")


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
    welcome = top.add_parser("onboard", help="review the first-use profiles, without changing your system")
    welcome.add_argument("choice", nargs="?", choices=ONBOARD_CHOICES)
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
                install_request(args.packages, yes=args.yes)
            elif args.command == "remove":
                exact_packages(args.packages)
                apt_apply([APT] + (["-y"] if args.yes else []) + ["remove", "--"] + args.packages)
            elif args.command == "upgrade" and args.packages:
                apt_install(args.packages, yes=args.yes, only_upgrade=True)
            elif args.command == "update":
                run([APT, "-o", "APT::Update::Error-Mode=any", "update"])
            else:
                apt_apply([APT] + (["-y"] if args.yes else []) + ["upgrade"])
    elif args.command == "list":
        run([DPKG, "-W"])
    elif args.command == "search":
        run([CACHE, "search", "--", args.query])
    elif args.command == "info":
        exact_packages([args.query])
        run([CACHE, "show", "--", args.query])
    elif args.command == "onboard":
        onboard(args.choice)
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
    except KeyboardInterrupt:
        print("\nlpkg: cancelled", file=sys.stderr)
        sys.exit(130)
    except (Error, OSError, ValueError, subprocess.CalledProcessError) as exc:
        print("lpkg:", exc, file=sys.stderr)
        sys.exit(1)
