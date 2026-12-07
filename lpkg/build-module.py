#!/usr/bin/python3
"""Build a local .lmod bundle from a source directory."""
import argparse
from pathlib import Path
import zipfile
import runtime

p = argparse.ArgumentParser()
p.add_argument("source", type=Path)
p.add_argument("output", type=Path)
args = p.parse_args()
source = args.source.resolve()
output = args.output.resolve()
if output.is_relative_to(source):
    p.error("output must be outside source")
runtime.read_manifest(source / "module.json")
with zipfile.ZipFile(output, "x", compression=zipfile.ZIP_DEFLATED) as archive:
    for path in sorted(source.rglob("*")):
        if path.is_symlink():
            p.error("symlinks are unsupported")
        if path.is_file():
            archive.write(path, path.relative_to(source).as_posix())
