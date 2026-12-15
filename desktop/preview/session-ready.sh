#!/bin/bash
set -euo pipefail
[[ "${XDG_SESSION_TYPE:-}" == x11 ]]
mkdir -p "$HOME/.cache"
exec >"$HOME/.cache/lunara-session-preview.log" 2>&1
trap 'status=$?; if ((status != 0)); then echo "Session check failed: $status"; touch "$HOME/.cache/lunara-preview-failed"; fi' EXIT
rm -f "$HOME/.cache"/lunara-{desktop-ready,settings-ready,preview-failed}
# Wait for the actual window manager and Plasma desktop, not merely SDDM.
for attempt in {1..90}; do
    if pgrep -u "$UID" -x kwin_x11 >/dev/null &&
       pgrep -u "$UID" -x plasmashell >/dev/null &&
       xprop -root _NET_SUPPORTING_WM_CHECK | grep -q 'window id #' &&
       xwininfo -root -tree | grep -q 'Plasma'; then
        break
    fi
    sleep 2
done
pgrep -u "$UID" -x kwin_x11 >/dev/null
pgrep -u "$UID" -x plasmashell >/dev/null
xprop -root _NET_SUPPORTING_WM_CHECK | grep -q 'window id #'
# Prefer a useful screenshot resolution if the virtual GPU exposes it.
if xrandr | grep -q '^[[:space:]]*1280x800[[:space:]]'; then
    xrandr -s 1280x800 || true
fi
# Apply appearance without erasing any existing desktop containments.
plasma-apply-lookandfeel -a org.lunara.desktop
plasma-apply-desktoptheme lunara
plasma-apply-cursortheme LunaraCursor
kwriteconfig6 --file kwinrc --group org.kde.kdecoration2 --key library org.kde.breeze
kwriteconfig6 --file kwinrc --group org.kde.kdecoration2 --key theme Breeze
dbus-send --session --print-reply --dest=org.kde.KWin /KWin org.kde.KWin.reconfigure
plasma-apply-colorscheme LunaraDark
plasma-apply-wallpaperimage /usr/share/lunara/wallpaper.png
kwriteconfig6 --file kdeglobals --group Icons --key Theme Lunara
layout=/usr/share/plasma/look-and-feel/org.lunara.desktop/contents/layouts/org.kde.plasma.desktop-layout.js
dbus-send --session --print-reply --dest=org.kde.plasmashell /PlasmaShell org.kde.PlasmaShell.evaluateScript string:"$(cat "$layout")"
[[ "$(kreadconfig6 --file plasmarc --group Theme --key name)" == lunara ]]
[[ "$(kreadconfig6 --file kdeglobals --group Icons --key Theme)" == Lunara ]]
[[ "$(kreadconfig6 --file kcminputrc --group Mouse --key cursorTheme)" == LunaraCursor ]]
/usr/lib/lunara/verify-x11 panel
# Normal Live sessions stop here; only our explicitly marked CI VM opens test apps.
if [[ "$(cat /sys/class/dmi/id/product_name 2>/dev/null || true)" != "Lunara CI Preview" ]]; then
    exit 0
fi
# Confirm each bundled application renders a real X11 window before the desktop capture.
for app in task-manager update; do
    QT_QUICK_BACKEND=software "lunara-$app" --theme dark >"$HOME/.cache/lunara-$app-preview.log" 2>&1 &
    pid=$!
    /usr/lib/lunara/verify-x11 "$app" "$pid"
    kill -0 "$pid"
    kill "$pid"
    wait "$pid" || true
done
/usr/lib/lunara/verify-x11 panel
printf 'x11\n' > "$HOME/.cache/lunara-desktop-ready"

# Do not open Settings until the host has actually captured the desktop.
for attempt in {1..100}; do
    [[ -f /run/lunara-preview/desktop-captured ]] && break
    sleep 1
done
[[ -f /run/lunara-preview/desktop-captured ]]
QT_QUICK_BACKEND=software lunara-settings --theme dark --page appearance >"$HOME/.cache/lunara-settings-preview.log" 2>&1 &
settings_pid=$!
/usr/lib/lunara/verify-x11 settings "$settings_pid"
kill -0 "$settings_pid"
/usr/lib/lunara/verify-x11 panel
printf 'ready\n' > "$HOME/.cache/lunara-settings-ready"
