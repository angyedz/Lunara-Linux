#!/bin/bash
set -euo pipefail
for attempt in {1..180}; do
    if [[ -f /home/lunara/.cache/lunara-desktop-ready ]] &&
       pgrep -u lunara -x kwin_x11 >/dev/null &&
       pgrep -u lunara -x plasmashell >/dev/null; then
        echo LUNARA_DESKTOP_READY
        for wait in {1..90}; do
            if [[ -f /home/lunara/.cache/lunara-settings-ready ]] &&
               pgrep -u lunara -x lunara-settings >/dev/null; then
                echo LUNARA_SETTINGS_READY
                exit 0
            fi
            sleep 2
        done
        cat /home/lunara/.cache/lunara-settings-preview.log || true
        echo LUNARA_DESKTOP_FAILED
        exit 1
    fi
    sleep 2
done
systemctl status sddm --no-pager || true
loginctl list-sessions --no-pager || true
journalctl -b -u sddm --no-pager -n 60 || true
echo LUNARA_DESKTOP_FAILED
exit 1
