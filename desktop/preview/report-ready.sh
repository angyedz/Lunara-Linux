#!/bin/bash
set -euo pipefail
# Do not run the screenshot-only service on ordinary Live boots.
[[ "$(cat /sys/class/dmi/id/product_name 2>/dev/null || true)" == "Lunara CI Preview" ]] || exit 0
cache=/home/lunara/.cache
diagnostics() {
    for log in "$cache/lunara-session-preview.log" "$cache/lunara-settings-preview.log" "$cache/lunara-task-manager-preview.log" "$cache/lunara-update-preview.log"; do
        if [[ -f "$log" ]]; then echo "=== $log ==="; tail -100 "$log"; fi
    done
    journalctl -b --no-pager -n 100 _UID="$(id -u lunara)" || true
}
trap 'diagnostics' EXIT
install -d -m 755 /run/lunara-preview
rm -f /run/lunara-preview/desktop-captured
port=/dev/virtio-ports/org.lunara.preview
for attempt in {1..180}; do
    if [[ -f "$cache/lunara-preview-failed" ]]; then break; fi
    if [[ -f "$cache/lunara-desktop-ready" ]] &&
       pgrep -u lunara -x kwin_x11 >/dev/null &&
       pgrep -u lunara -x plasmashell >/dev/null; then
        [[ -c "$port" ]] || { echo LUNARA_PREVIEW_CONTROL_MISSING; echo LUNARA_DESKTOP_FAILED; exit 1; }
        echo LUNARA_DESKTOP_READY
        if timeout 65 bash -c 'IFS= read -r command < "$1" && [[ "$command" == desktop-captured ]]' _ "$port"; then
            echo LUNARA_DESKTOP_CAPTURE_ACKED
        else
            echo "LUNARA_PREVIEW_CAPTURE_ACK_FAILED status=$?"
            echo LUNARA_DESKTOP_FAILED
            exit 1
        fi
        touch /run/lunara-preview/desktop-captured
        for wait in {1..90}; do
            if [[ -f "$cache/lunara-preview-failed" ]]; then break; fi
            if [[ -f "$cache/lunara-settings-ready" ]] &&
               pgrep -u lunara -x lunara-settings >/dev/null; then
                echo LUNARA_SETTINGS_READY
                exit 0
            fi
            sleep 2
        done
        break
    fi
    sleep 2
done
systemctl status sddm --no-pager || true
loginctl list-sessions --no-pager || true
diagnostics
trap - EXIT
echo LUNARA_DESKTOP_FAILED
exit 1
