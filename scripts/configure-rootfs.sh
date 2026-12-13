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
elif [[ ${LUNARA_PROFILE:-base} == installer-admission ]]; then
    # Stage a normal login-capable KDE installation, never the live autologin
    # configuration. The admission ISO itself selects text mode at boot.
    systemctl --root="$root" enable sddm.service
    systemctl --root="$root" set-default graphical.target
elif [[ ${LUNARA_PROFILE:-base} == installer-preflight ]]; then
    install -Dm644 "$repo/scripts/lunara-installer-preflight.py" "$root/usr/lib/lunara/installer-preflight.py"
    install -Dm755 "$repo/installer/preflight/run" "$root/usr/lib/lunara/installer-preflight-run"
    install -Dm644 "$repo/installer/preflight/preflight.service"         "$root/etc/systemd/system/lunara-installer-preflight.service"
    systemctl --root="$root" enable lunara-installer-preflight.service
fi

# Use the target dpkg so the ISO records ownership and future APT upgrades
# replace the same files. No persistent module state is owned by the package.
deb=${LUNARA_LPKG_DEB:?build the lpkg package before configuring the rootfs}
inside=$(mktemp "$root/tmp/lunara-lpkg.XXXXXXXX.deb")
trap 'rm -f -- "$inside"' EXIT
install -m644 "$deb" "$inside"
chroot "$root" dpkg -i "/tmp/${inside##*/}"
test "$(chroot "$root" dpkg-query -W -f='${db:Status-Status}' lunara-lpkg)" = installed
