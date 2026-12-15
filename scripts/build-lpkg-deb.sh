#!/usr/bin/env bash
set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
output=${1:?usage: build-lpkg-deb.sh OUTPUT.deb [DEBIAN_VERSION]}
version=${2:-$(cat "$repo/lpkg/deb-version")}
dpkg --validate-version "$version"
mkdir -p "$(dirname "$output")"
stage=$(mktemp -d)
chmod 0755 "$stage"
trap 'rm -rf -- "$stage"' EXIT

install -d -m755 "$stage/DEBIAN"
cat > "$stage/DEBIAN/control" <<CONTROL
Package: lunara-lpkg
Version: $version
Section: admin
Priority: optional
Architecture: all
Depends: apt, ca-certificates, openssl, python3 (>= 3.10), systemd
Maintainer: Lunara Linux
Description: Lunara package frontend and module runtime
 lpkg manages native packages via APT. Its separate module runtime
 installs and manages opt-in Lunara extensions.
CONTROL
install -Dm755 "$repo/lpkg/lpkg.py" "$stage/usr/bin/lpkg"
install -Dm644 "$repo/lpkg/profiles.json" "$stage/usr/share/lunara/profiles.json"
install -Dm644 "$repo/lpkg/org.lunara.Welcome.desktop" "$stage/usr/share/applications/org.lunara.Welcome.desktop"
install -Dm644 "$repo/lpkg/module-catalog.json" "$stage/usr/share/lunara/module-catalog.json"
install -Dm755 "$repo/lpkg/lunara-modules-generator" "$stage/usr/lib/systemd/system-generators/lunara-modules"
install -Dm644 "$repo/lpkg/examples/network-priority.json" "$stage/usr/share/lunara/modules/examples/network-priority.json"
for engine in extensions.py runtime.py apt_guard.py ota.py module_api.py module_review.py module_catalog.py; do
    install -Dm644 "$repo/lpkg/$engine" "$stage/usr/lib/lunara/$engine"
done
for unit in "$repo"/lpkg/systemd/*.service "$repo"/lpkg/systemd/*.timer; do
    install -Dm644 "$unit" "$stage/usr/lib/systemd/system/${unit##*/}"
done
install -Dm644 "$repo/lpkg/README.md" "$stage/usr/share/doc/lunara-lpkg/README.md"
# Never ship files under /var/lib or /etc: module state and local policy belong to the system owner.
dpkg-deb --root-owner-group --build "$stage" "$output"
