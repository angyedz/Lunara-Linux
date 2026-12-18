#!/bin/bash
set -euo pipefail
[[ "${XDG_SESSION_TYPE:-}" == x11 ]]
mkdir -p "$HOME/.cache"
exec >"$HOME/.cache/lunara-session-preview.log" 2>&1
trap 'status=$?; if ((status != 0)); then echo "Session check failed: $status"; touch "$HOME/.cache/lunara-preview-failed"; fi' EXIT
rm -f "$HOME/.cache"/lunara-{desktop-ready,settings-ready,preview-failed,appearance-ready}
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
# Normal Live users keep their later theme changes. Fresh CI sessions always
# exercise the packaged defaults in a disposable home.
preview_product=$(cat /sys/class/dmi/id/product_name 2>/dev/null || true)
style_stamp="$HOME/.cache/lunara-appearance-initialized"
if [[ "$preview_product" == "Lunara CI Preview" || ! -e "$style_stamp" ]]; then
    plasma-apply-lookandfeel -a org.lunara.desktop
    plasma-apply-desktoptheme lunara
    plasma-apply-cursortheme LunaraCursor
    dbus-send --session --print-reply --dest=org.kde.KWin /KWin org.kde.KWin.reconfigure
    plasma-apply-colorscheme LunaraDark
    plasma-apply-wallpaperimage /usr/share/lunara/wallpaper.png
    kwriteconfig6 --file kdeglobals --group Icons --key Theme Lunara
    layout=/usr/share/plasma/look-and-feel/org.lunara.desktop/contents/layouts/org.kde.plasma.desktop-layout.js
    dbus-send --session --print-reply --dest=org.kde.plasmashell /PlasmaShell org.kde.PlasmaShell.evaluateScript string:"$(cat "$layout")"
    [[ "$(kreadconfig6 --file plasmarc --group Theme --key name)" == lunara ]]
    [[ "$(kreadconfig6 --file kdeglobals --group Icons --key Theme)" == Lunara ]]
    [[ "$(kreadconfig6 --file kcminputrc --group Mouse --key cursorTheme)" == LunaraCursor ]]
    touch "$style_stamp"
fi
# Only our explicitly marked CI VM opens test apps.
[[ "$preview_product" == "Lunara CI Preview" ]] || exit 0
/usr/lib/lunara/verify-x11 panel
# Test both native preference changes through the real session services; our
# test restores the initial Dark palette before rendering the Desktop shots.
/usr/lib/lunara/verify-appearance
printf 'dark-light-dark\n' > "$HOME/.cache/lunara-appearance-ready"
# Confirm each bundled application renders a real X11 window before the desktop capture.
for app in task-manager update; do
    QT_QUICK_BACKEND=software "lunara-$app" --theme system >"$HOME/.cache/lunara-$app-preview.log" 2>&1 &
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
QT_QUICK_BACKEND=software lunara-settings --theme system --page appearance >"$HOME/.cache/lunara-settings-preview.log" 2>&1 &
settings_pid=$!
/usr/lib/lunara/verify-x11 settings "$settings_pid"
kill -0 "$settings_pid"
/usr/lib/lunara/verify-x11 panel
printf 'ready\n' > "$HOME/.cache/lunara-settings-ready"
