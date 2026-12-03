#!/bin/bash
set -euo pipefail
[[ "${XDG_SESSION_TYPE:-}" == x11 ]]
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
plasma-apply-colorscheme LunaraDark
plasma-apply-wallpaperimage /usr/share/lunara/wallpaper.png
kwriteconfig6 --file kdeglobals --group Icons --key Theme Lunara
sleep 5
mkdir -p "$HOME/.cache"
printf 'x11\n' > "$HOME/.cache/lunara-desktop-ready"

sleep 20
LUNARA_UI_THEME=dark QT_QUICK_BACKEND=software lunara-settings >"$HOME/.cache/lunara-settings-preview.log" 2>&1 &
for attempt in {1..60}; do
    if xwininfo -root -tree | grep -q 'Lunara Settings'; then
        sleep 4
        printf 'ready\n' > "$HOME/.cache/lunara-settings-ready"
        exit 0
    fi
    sleep 2
done
exit 1
