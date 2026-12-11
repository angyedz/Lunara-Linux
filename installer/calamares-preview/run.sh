#!/usr/bin/env bash
# Builds one throwaway, diskless fixture; does not launch a host installer.
set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
context=$(mktemp -d)
image="lunara-calamares-ui-fixture:$(basename "$context" | tr '[:upper:]' '[:lower:]')"
container="lunara-calamares-ui-$(basename "$context" | tr '[:upper:]' '[:lower:]')"
cleanup() {
    timeout --kill-after=3s 10s docker rm -f "$container" >/dev/null 2>&1 || true
    timeout --kill-after=3s 10s docker image rm "$image" >/dev/null 2>&1 || true
    rm -rf -- "$context"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
cp -R "$repo/installer/calamares-preview/config" "$context/config"
install -m644 "$repo/installer/calamares-preview/Dockerfile" "$context/Dockerfile"
install -m644 "$repo/installer/calamares-preview/probe.py" "$context/probe.py"
install -m644 "$repo/branding/logo.svg" "$context/config/branding/lunara-preview/lunara.svg"
echo "[calamares-ui host] building the isolated Ubuntu image"
timeout --kill-after=10s 8m docker build --pull --tag "$image" "$context"
echo "[calamares-ui host] starting offline fixture container (110s limit)"
timeout --signal=TERM --kill-after=5s 110s docker run --init --rm --name "$container" --network none --read-only --cap-drop ALL --security-opt no-new-privileges \
    --tmpfs /tmp:rw,noexec,nosuid,nodev,size=128m \
    --tmpfs /run:rw,noexec,nosuid,nodev,size=32m \
    --pids-limit 128 "$image"
