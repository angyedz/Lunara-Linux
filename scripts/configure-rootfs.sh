#!/usr/bin/env bash
set -euo pipefail
root=$1
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

install -Dm755 "$repo/rootfs/usr/lib/lunara/smoke-check" "$root/usr/lib/lunara/smoke-check"
install -Dm644 "$repo/rootfs/etc/systemd/system/lunara-smoke.service" "$root/etc/systemd/system/lunara-smoke.service"
install -Dm600 "$repo/rootfs/etc/netplan/01-lunara-network-manager.yaml" "$root/etc/netplan/01-lunara-network-manager.yaml"
systemctl --root="$root" enable NetworkManager.service systemd-resolved.service lunara-smoke.service
printf 'lunara\n' > "$root/etc/hostname"
printf '127.0.0.1 localhost\n127.0.1.1 lunara\n' > "$root/etc/hosts"
# Leave upstream os-release intact until release metadata is designed.
# A live image must not contain a persistent machine ID.
: > "$root/etc/machine-id"

if [[ ${LUNARA_PROFILE:-base} == desktop ]]; then
    bash "$repo/desktop/preview/configure.sh" "$root"
fi

# Install lpkg. The native OS needs no module registry or registration.
install -Dm755 "$repo/lpkg/lpkg.py" "$root/usr/bin/lpkg"
install -Dm644 "$repo/lpkg/profiles.json" "$root/usr/share/lunara/profiles.json"

install -Dm644 "$repo/lpkg/extensions.py" "$root/usr/lib/lunara/extensions.py"
install -Dm755 "$repo/lpkg/lunara-modules-generator" "$root/usr/lib/systemd/system-generators/lunara-modules"
install -Dm644 "$repo/lpkg/examples/network-priority.json" "$root/usr/share/lunara/modules/examples/network-priority.json"

# Runtime bundles are independent of dpkg and stored on the normal filesystem.
install -d -m755 "$root/var/lib/lunara/modules"
install -Dm644 "$repo/lpkg/runtime.py" "$root/usr/lib/lunara/runtime.py"
for engine in apt_guard.py ota.py module_api.py; do
    install -Dm644 "$repo/lpkg/$engine" "$root/usr/lib/lunara/$engine"
done
install -Dm644 "$repo/lpkg/systemd/lunara-module-ota.timer" "$root/usr/lib/systemd/system/lunara-module-ota.timer"
for unit in "$repo"/lpkg/systemd/*.service; do
    install -Dm644 "$unit" "$root/usr/lib/systemd/system/${unit##*/}"
done
