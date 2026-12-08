#!/usr/bin/python3
"""Stage a signed OTA snapshot offline; does not publish or copy the key."""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

import ota
import runtime


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--key", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--days", type=int, default=7, choices=range(1, 32))
    parser.add_argument("bundles", type=Path, nargs="+")
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists():
        parser.error("output already exists: supply a new staging directory")
    key = args.key.resolve(strict=True)
    typ = subprocess.check_output(["/usr/bin/openssl", "pkey", "-in", str(key),
                                   "-text_pub", "-noout"], text=True)
    ota.need(typ.startswith("ED25519 Public-Key:"), "signing key must be Ed25519")
    with tempfile.TemporaryDirectory(prefix=".ota-stage-", dir=output.parent) as temp:
        staging = Path(temp) / "snapshot"
        (staging / "bundles").mkdir(parents=True)
        index = {"schema": 1, "expires": (datetime.now(timezone.utc) + timedelta(days=args.days))
                 .strftime("%Y-%m-%dT%H:%M:%SZ"), "modules": {}}
        for bundle in args.bundles:
            with bundle.open("rb") as stream:
                data = stream.read(ota.MAX_ARCHIVE + 1)
            ota.need(0 < len(data) <= ota.MAX_ARCHIVE, "invalid bundle size")
            digest = hashlib.sha256(data).hexdigest()
            target = staging / "bundles" / (digest + ".lmod")
            target.write_bytes(data)
            with tempfile.TemporaryDirectory() as unpacked:
                obj = runtime.unpack(target, Path(unpacked))
            ota.need(obj["mode"] != "native", "root/native modules cannot be published through OTA")
            ota.need(obj["id"] not in index["modules"], "only one version per module per snapshot")
            index["modules"][obj["id"]] = dict(version=obj["version"], sha256=digest, size=len(data))
        payload = (json.dumps(index, sort_keys=True, indent=2) + "\n").encode()
        ota.parse(payload)
        manifest = staging / "index.json"
        manifest.write_bytes(payload)
        subprocess.run(["/usr/bin/openssl", "pkeyutl", "-sign", "-rawin", "-inkey", str(key),
                        "-in", str(manifest), "-out", str(staging / "index.sig")], check=True)
        shutil.move(staging, output)


if __name__ == "__main__":
    main()
