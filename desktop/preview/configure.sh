#!/usr/bin/env bash
set -euo pipefail
root=$1
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# This is a throwaway live profile, not an installed-system autologin policy.
test -f "$root/usr/share/xsessions/plasmax11.desktop"
test -x "$root/usr/bin/kwin_x11"
install -Dm644 "$here/sddm.conf" "$root/usr/share/lunara/preview-sddm.conf"
install -Dm644 "$here/sddm.conf" "$root/etc/sddm.conf.d/99-lunara-preview.conf"
install -Dm644 "$here/sddm-preview.conf" "$root/etc/systemd/system/sddm.service.d/99-lunara-preview.conf"
install -Dm755 "$here/session-ready.sh" "$root/usr/lib/lunara/desktop-session-ready"
install -Dm755 "$here/report-ready.sh" "$root/usr/lib/lunara/report-desktop-ready"
install -Dm644 "$here/session-ready.desktop" "$root/etc/xdg/autostart/lunara-desktop-ready.desktop"
install -Dm644 "$here/preview-ready.service" "$root/etc/systemd/system/lunara-desktop-ready.service"
install -Dm644 "$here/kdeglobals" "$root/etc/xdg/kdeglobals"
systemctl --root="$root" enable sddm.service lunara-desktop-ready.service
systemctl --root="$root" set-default graphical.target
