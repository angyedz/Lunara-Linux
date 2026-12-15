#!/usr/bin/env bash
# Builds one throwaway, diskless fixture; does not launch a host installer.
set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
profile=${1:-welcome}
case "$profile" in
    welcome) config="$repo/installer/calamares-preview/config"; branding=lunara-preview ;;
    prewrite) config="$repo/installer/calamares-write/config"; branding=lunara-prewrite ;;
    live) config="$repo/installer/calamares-live/config"; branding=lunara-live ;;
    *) echo "Unknown diskless Calamares profile: $profile" >&2; exit 2 ;;
esac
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
cp -R "$config" "$context/config"
mkdir "$context/jobs"
if [[ "$profile" == prewrite ]]; then
    cp -R "$repo/installer/calamares-write/jobs/lunara-fixture-prewrite" "$context/jobs/"
else
    touch "$context/jobs/.empty"
fi
install -m644 "$repo/installer/calamares-preview/Dockerfile" "$context/Dockerfile"
install -m644 "$repo/installer/calamares-preview/probe.py" "$context/probe.py"
install -m644 "$repo/branding/logo.svg" "$context/config/branding/$branding/lunara.svg"
echo "[calamares-ui host] building the isolated Ubuntu image"
timeout --kill-after=10s 8m docker build --pull --tag "$image" --build-arg "PROFILE=$profile" "$context"
echo "[calamares-ui host] starting offline fixture container (110s limit)"
user=()
if [[ "$profile" == live ]]; then
    user=(--user 1000:1000)
fi
timeout --signal=TERM --kill-after=5s 110s docker run --init --rm --name "$container" "${user[@]}" --network none --read-only --cap-drop ALL --security-opt no-new-privileges \
    --tmpfs /tmp:rw,noexec,nosuid,nodev,size=128m \
    --tmpfs /run:rw,noexec,nosuid,nodev,size=32m \
    --pids-limit 128 "$image"
