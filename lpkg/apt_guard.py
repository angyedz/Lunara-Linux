"""Check the package plan without taking package ownership away from APT."""
import os
import re
import subprocess

import runtime


def planned_versions(output):
    changes = {}
    pattern = r"^Inst (\S+)(?: \[[^\]]+\])? \(([^\s()]+)(?: [^\n]*)?\)$"
    for line in output.splitlines():
        if line.startswith("Inst "):
            match = re.fullmatch(pattern, line)
            runtime.check(match, "cannot interpret APT's install plan")
            name, version = match.groups()
        elif line.startswith(("Remv ", "Purg ")):
            name, version = line.split()[1], None
        else:
            continue
        runtime.check(name not in changes, "duplicate package in APT plan")
        changes[name] = version
    return changes


def check_plan(args, modules, always=False):
    dependencies = {pkg for obj in modules for pkg in obj["packages"]}
    if not dependencies and not always:
        return
    simulation = subprocess.run([args[0], "-s", *args[1:]], check=True, text=True,
                                stdout=subprocess.PIPE, env=dict(os.environ, LC_ALL="C")).stdout
    changes = planned_versions(simulation)
    native = subprocess.check_output(["/usr/bin/dpkg", "--print-architecture"], text=True).strip()
    for obj in modules:
        for name in obj["packages"]:
            keys = [x for x in (name, f"{name}:{native}") if x in changes]
            if not keys:
                continue
            affected = [changes[x] for x in keys]
            runtime.check(all(runtime.compatible(obj, name, ver) for ver in affected),
                          f"APT plan breaks {obj['id']}: {name}. Update or remove the module first.")
    return changes, native
