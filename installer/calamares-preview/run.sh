#!/usr/bin/env bash
# Builds one throwaway, diskless fixture; does not launch a host installer.
set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
context=$(mktemp -d)
image="lunara-calamares-ui-fixture:$(basename "$context" | tr '[:upper:]' '[:lower:]')"
cleanup() {
    docker image rm "$image" >/dev/null 2>&1 || true
    rm -rf -- "$context"
}
trap cleanup EXIT
cp -R "$repo/installer/calamares-preview/config" "$context/config"
install -m644 "$repo/installer/calamares-preview/Dockerfile" "$context/Dockerfile"
install -m644 "$repo/installer/calamares-preview/probe.py" "$context/probe.py"
install -m644 "$repo/branding/logo.svg" "$context/config/branding/lunara-preview/lunara.svg"
docker build --pull --tag "$image" "$context"
docker run --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges \
    --tmpfs /tmp:rw,noexec,nosuid,nodev,size=128m \
    --tmpfs /run:rw,noexec,nosuid,nodev,size=32m \
    --pids-limit 128 "$image"
