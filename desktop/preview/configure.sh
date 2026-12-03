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
install -Dm755 "$here/verify-x11.py" "$root/usr/lib/lunara/verify-x11"
install -Dm755 "$here/report-ready.sh" "$root/usr/lib/lunara/report-desktop-ready"
install -Dm644 "$here/session-ready.desktop" "$root/etc/xdg/autostart/lunara-desktop-ready.desktop"
install -Dm644 "$here/preview-ready.service" "$root/etc/systemd/system/lunara-desktop-ready.service"
install -Dm644 "$here/kdeglobals" "$root/etc/xdg/kdeglobals"
repo="$(cd "$here/../.." && pwd)"
install -Dm644 "$repo/branding/LunaraDark.colors" "$root/usr/share/color-schemes/LunaraDark.colors"
install -Dm644 "$repo/branding/logo.svg" "$root/usr/share/lunara/logo.svg"
install -Dm644 "$repo/build/branding/wallpaper.png" "$root/usr/share/lunara/wallpaper.png"
install -Dm644 "$repo/branding/icons/index.theme" "$root/usr/share/icons/Lunara/index.theme"
while IFS= read -r -d '' icon; do
    relative="${icon#"$repo/branding/icons/"}"
    install -Dm644 "$icon" "$root/usr/share/icons/Lunara/$relative"
done < <(find "$repo/branding/icons/scalable" -type f -name '*.svg' -print0)
# Native Plasma styles and the global look-and-feel package.
for package in desktoptheme/lunara look-and-feel/org.lunara.desktop plasmoids/org.lunara.clock; do
    while IFS= read -r -d '' asset; do
        relative="${asset#"$repo/branding/plasma/"}"
        install -Dm644 "$asset" "$root/usr/share/plasma/$relative"
    done < <(find "$repo/branding/plasma/$package" -type f -print0)
done
install -Dm644 "$here/plasmarc" "$root/etc/xdg/plasmarc"
install -Dm644 "$here/kwinrc" "$root/etc/xdg/kwinrc"
install -Dm644 "$here/kcminputrc" "$root/etc/xdg/kcminputrc"
for asset in "$repo"/branding/aurorae/Lunara/*; do
    install -Dm644 "$asset" "$root/usr/share/aurorae/themes/Lunara/$(basename "$asset")"
done
test -s "$repo/build/branding/LunaraCursor/cursors/left_ptr"
mkdir -p "$root/usr/share/icons/LunaraCursor"
cp -a "$repo/build/branding/LunaraCursor/." "$root/usr/share/icons/LunaraCursor/"

test -x "$repo/build/settings/lunara-settings"
install -Dm755 "$repo/build/settings/lunara-settings" "$root/usr/bin/lunara-settings"
install -Dm644 "$repo/desktop/settings/org.lunara.Settings.desktop" "$root/usr/share/applications/org.lunara.Settings.desktop"
systemctl --root="$root" enable sddm.service lunara-desktop-ready.service
systemctl --root="$root" set-default graphical.target
