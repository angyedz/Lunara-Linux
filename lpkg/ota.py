"""Opt-in signed OTA for installed LMR extensions, not for Ubuntu packages."""
from datetime import datetime, timedelta, timezone
import hashlib
from pathlib import Path
import re
import stat
import subprocess
import tempfile
from urllib.parse import urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, Request

import runtime

CONFIG = Path("/etc/lunara/module-ota")
MAX_INDEX = runtime.MAX_MANIFEST
MAX_ARCHIVE = runtime.MAX_TOTAL + 1024 * 1024


class Error(Exception):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise Error("OTA URLs must not redirect")


def need(ok, message):
    if not ok:
        raise Error(message)


def trusted(root, name):
    path = root / name
    for parent in (root.parent, root, path):
        st = parent.lstat()
        wanted = stat.S_ISREG if parent == path else stat.S_ISDIR
        need(st.st_uid == 0 and wanted(st.st_mode) and not st.st_mode & 0o022,
             "OTA configuration must be root-owned and non-writable by other users")
    return path


def get(url, maximum):
    request = Request(url, headers={"User-Agent": "Lunara-lpkg/0.6"})
    with build_opener(NoRedirect()).open(request, timeout=15) as stream:
        data = stream.read(maximum + 1)
    need(len(data) <= maximum, "OTA response too large")
    return data


def verify(key, payload, signature):
    need(len(signature) == 64, "invalid Ed25519 signature length")
    with tempfile.TemporaryDirectory(prefix="lunara-verify-") as directory:
        payload_path = Path(directory) / "index.json"
        signature_path = Path(directory) / "index.sig"
        payload_path.write_bytes(payload)
        signature_path.write_bytes(signature)
        args = ["/usr/bin/openssl", "pkeyutl", "-verify", "-pubin", "-rawin",
                "-inkey", str(key), "-in", str(payload_path), "-sigfile", str(signature_path)]
        result = subprocess.run(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        need(result.returncode == 0, "OTA catalog signature verification failed")


def parse(payload, now=None):
    obj = runtime.json_load(payload)
    need(isinstance(obj, dict) and set(obj) == {"schema", "expires", "modules"}
         and type(obj["schema"]) is int and obj["schema"] == 1, "invalid OTA catalog schema")
    expires = datetime.strptime(obj["expires"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    now = now or datetime.now(timezone.utc)
    need(now < expires <= now + timedelta(days=31), "expired or overly long-lived OTA catalog")
    modules = obj["modules"]
    need(isinstance(modules, dict) and len(modules) <= 128, "invalid OTA module list")
    for key, entry in modules.items():
        runtime.module_id(key)
        need(isinstance(entry, dict) and set(entry) == {"version", "sha256", "size"},
             "invalid OTA entry")
        version = entry["version"]
        need(isinstance(version, str) and re.fullmatch(r"[0-9][A-Za-z0-9.+:~\-]{0,127}", version)
             and subprocess.run(["/usr/bin/dpkg", "--validate-version", version]).returncode == 0,
             "invalid OTA version")
        need(isinstance(entry["sha256"], str) and re.fullmatch(r"[0-9a-f]{64}", entry["sha256"]),
             "invalid OTA digest")
        need(type(entry["size"]) is int and 0 < entry["size"] <= MAX_ARCHIVE, "invalid OTA size")
    return modules


def allowed_modules(root=CONFIG):
    path = trusted(root, "allowed-modules")
    with path.open("rb") as stream:
        raw = stream.read(8193)
    need(len(raw) <= 8192, "OTA module allowlist too large")
    return {runtime.module_id(line.strip()) for line in raw.decode("ascii").splitlines()
            if line.strip() and not line.lstrip().startswith("#")}


def catalog(root=CONFIG):
    path = trusted(root, "origin")
    with path.open("rb") as stream:
        base = stream.read(1025).decode("ascii").strip().rstrip("/")
    url = urlsplit(base)
    need(len(base) <= 1024 and all(32 < ord(c) < 127 for c in base)
         and url.scheme == "https" and url.hostname and not (url.username or url.password
                                                            or url.query or url.fragment),
         "OTA origin must be a plain HTTPS URL")
    key = trusted(root, "publisher.pem")
    # Require the pinned key to actually be Ed25519.
    key_type = subprocess.check_output(["/usr/bin/openssl", "pkey", "-pubin", "-in", str(key),
                                        "-text_pub", "-noout"], text=True)
    need(key_type.startswith("ED25519 Public-Key:"), "OTA publisher key must be Ed25519")
    payload = get(base + "/index.json", MAX_INDEX)
    verify(key, payload, get(base + "/index.sig", 64))
    return base, parse(payload)


def update(store, base, current, entry):
    bundle = get(base + "/bundles/" + entry["sha256"] + ".lmod", entry["size"])
    need(len(bundle) == entry["size"] and hashlib.sha256(bundle).hexdigest() == entry["sha256"],
         "OTA bundle digest or length mismatch")
    with tempfile.TemporaryDirectory(prefix="lunara-ota-") as directory:
        path = Path(directory) / "update.lmod"
        path.write_bytes(bundle)
        return store.upgrade(path, allow_network=current["mode"] == "hybrid",
                             expected=(current["id"], current["version"], entry["version"]))


def execute(store, args):
    automatic = getattr(args, "automatic", False)
    key = getattr(args, "id", None)
    if args.ota_action == "apply":
        runtime.require_root()
        need(not runtime.safe_mode(), "OTA disabled in recovery mode")
        need(bool(key) != automatic, "choose one installed module or --automatic")
    entries = [store.get(key)] if key else store.entries()
    eligible = [obj for obj in entries if obj["mode"] != "native"]
    if not eligible:
        if key:
            raise Error("native/root modules require a separately reviewed local bundle")
        print("No OTA-eligible modules installed.")
        return
    if not CONFIG.exists():
        if key:
            raise Error("OTA publisher not configured")
        print("OTA publisher not configured.")
        return
    allowed = allowed_modules()
    eligible = [obj for obj in eligible if obj["id"] in allowed]
    if not eligible:
        if key:
            raise Error("module not enrolled for this OTA publisher")
        print("No installed modules enrolled for OTA.")
        return
    base, index = catalog()
    for current in eligible:
        module_id = current["id"]
        entry = index.get(module_id)
        if entry is None or not runtime.compare_versions(entry["version"], "gt", current["version"]):
            if key:
                print(module_id, "has no newer signed update")
            continue
        if args.ota_action == "check":
            print(module_id, current["version"], "->", entry["version"])
            continue
        try:
            if automatic and store.previous_path(module_id).exists():
                previous = store.previous(module_id)
                if runtime.compare_versions(previous["version"], "gt", current["version"]):
                    print(module_id, "deferred: a rollback was performed; use manual OTA to retry")
                    continue
            for obj in [current, *store.dependents(module_id)]:
                store.assert_quiescent(obj)
            result = update(store, base, current, entry)
            print(module_id, result["version"], "installed; previous version retained")
        except (Error, OSError, ValueError, RuntimeError, runtime.Error, subprocess.SubprocessError) as exc:
            if not automatic:
                raise
            print(module_id, "update deferred:", exc)
