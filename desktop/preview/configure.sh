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
install -Dm755 "$here/prepare-ci-session.sh" "$root/usr/lib/lunara/prepare-ci-session"
install -Dm755 "$here/session-ready.sh" "$root/usr/lib/lunara/desktop-session-ready"
install -Dm755 "$here/verify-x11.py" "$root/usr/lib/lunara/verify-x11"
install -Dm755 "$here/report-ready.sh" "$root/usr/lib/lunara/report-desktop-ready"
install -Dm644 "$here/session-ready.desktop" "$root/etc/xdg/autostart/lunara-desktop-ready.desktop"
install -Dm644 "$here/preview-ready.service" "$root/etc/systemd/system/lunara-desktop-ready.service"
install -Dm644 "$here/kdeglobals" "$root/etc/xdg/kdeglobals"
repo="$(cd "$here/../.." && pwd)"
install -Dm644 "$repo/branding/LunaraDark.colors" "$root/usr/share/color-schemes/LunaraDark.colors"
install -Dm644 "$repo/branding/LunaraLight.colors" "$root/usr/share/color-schemes/LunaraLight.colors"
# KDE's portal reports the actual Qt palette, not the General/ColorScheme name.
# Seed the same palette as a vendor default before the session starts.
awk '/^\[/ { emit = /^\[(Colors:.*|WM)\]$/ } emit' "$repo/branding/LunaraDark.colors" \
    >> "$root/etc/xdg/kdeglobals"
install -Dm644 "$here/kde-portals.conf" "$root/etc/xdg/xdg-desktop-portal/kde-portals.conf"
install -Dm644 "$here/breezerc" "$root/etc/xdg/breezerc"
install -Dm755 "$here/verify-appearance.py" "$root/usr/lib/lunara/verify-appearance"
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

for entry in settings:Settings task-manager:TaskManager update:Update; do
    app="${entry%%:*}"
    desktop_id="${entry#*:}"
    test -x "$repo/build/$app/lunara-$app"
    install -Dm755 "$repo/build/$app/lunara-$app" "$root/usr/bin/lunara-$app"
    install -Dm644 "$repo/desktop/$app/org.lunara.$desktop_id.desktop" "$root/usr/share/applications/org.lunara.$desktop_id.desktop"
    # Check the runtime linker inside the exact rootfs that will be shipped.
    deps=$(chroot "$root" ldd "/usr/bin/lunara-$app")
    if grep -q 'not found' <<< "$deps"; then
        printf '%s\n' "$deps" >&2
        exit 1
    fi
done
# These frontends belong to the desktop Live root only, not the installed payload.
live="$repo/installer/live"
install -Dm755 "$repo/installer/plan/plan.py" "$root/usr/lib/lunara/installer-plan.py"
install -Dm755 "$live/lunara-install-plan" "$root/usr/bin/lunara-install-plan"
install -Dm755 "$live/start-setup-preview.sh" "$root/usr/lib/lunara/start-setup-preview"
install -Dm644 "$live/start-setup-preview.desktop" "$root/etc/xdg/autostart/lunara-setup-preview.desktop"
install -Dm644 "$live/lunara-live-tty.service" "$root/etc/systemd/system/lunara-live-tty.service"
install -Dm644 "$live/tty-greeting.sh" "$root/etc/profile.d/lunara-live-tty.sh"
# This is a show-only Calamares profile, separate from the VM-only write fixture.
calamares="$root/usr/share/lunara/calamares-live"
test -x "$root/usr/bin/calamares"
test -d "$root/usr/share/calamares/qml"
mkdir -p "$calamares"
source="$repo/installer/calamares-live/config"
# Copy only regular profile assets; files in the ISO are root-owned and non-executable.
test -d "$source"
if find "$source" ! -type d ! -type f -print -quit | grep -q .; then
    echo "Unexpected nonregular Calamares live profile asset" >&2
    exit 1
fi
while IFS= read -r -d '' asset; do
    install -Dm644 "$asset" "$calamares/${asset#"$source/"}"
done < <(find "$source" -type f -print0)
ln -s /usr/share/calamares/qml "$calamares/qml"
# Assert the shipped profile remains show-only before producing any ISO.
python3 - "$calamares/settings.conf" <<'PYCFG'
import json
import sys
with open(sys.argv[1], encoding="utf-8") as file:
    cfg = json.load(file)
if cfg.get("sequence") != [{"show": ["welcome"]}] or cfg.get("instances"):
    raise SystemExit("Expected a show-only Calamares live profile with no module instances")
PYCFG
systemctl --root="$root" enable sddm.service lunara-desktop-ready.service lunara-live-tty.service
systemctl --root="$root" set-default graphical.target
