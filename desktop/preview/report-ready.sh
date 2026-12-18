#!/bin/bash

# A slow software-emulated boot can still be verifying the real panel and
# application windows after six minutes. The host's overall 720s cap remains.
STARTUP_TIMEOUT=540
SETTINGS_TIMEOUT=180
CACHE=/home/lunara/.cache

diagnostics() {
    local log
    for log in "$CACHE/lunara-session-preview.log" "$CACHE/lunara-settings-preview.log" "$CACHE/lunara-task-manager-preview.log" "$CACHE/lunara-update-preview.log"; do
        if [[ -f "$log" ]]; then echo "=== $log ==="; tail -100 "$log" || true; fi
    done
    journalctl -b --no-pager -n 100 _UID="$(id -u lunara)" || true
}

desktop_ready() {
    [[ -f "$1/lunara-desktop-ready" ]] &&
        pgrep -u lunara -x kwin_x11 >/dev/null &&
        pgrep -u lunara -x plasmashell >/dev/null
}

settings_ready() {
    [[ -f "$1/lunara-settings-ready" ]] &&
        pgrep -u lunara -x lunara-settings >/dev/null
}

# Poll only until the phase deadline, still failing immediately when the
# X11 session's window checks report failure.
wait_for_phase() {
    local timeout=$1 cache=$2 predicate=$3
    local deadline=$((SECONDS + timeout))
    while ((SECONDS < deadline)); do
        [[ ! -f "$cache/lunara-preview-failed" ]] || return 2
        if "$predicate" "$cache"; then return 0; fi
        sleep 2
    done
    [[ ! -f "$cache/lunara-preview-failed" ]] || return 2
    return 1
}

fail_preview() {
    local phase=$1 reason=timeout
    if [[ $2 == 2 ]]; then reason=session-check-failed; fi
    echo "LUNARA_PREVIEW_PHASE_FAILED phase=$phase reason=$reason"
    systemctl status sddm --no-pager || true
    loginctl list-sessions --no-pager || true
    diagnostics
    trap - EXIT
    echo LUNARA_DESKTOP_FAILED
    exit 1
}

main() {
    # Do not run the screenshot-only service on ordinary Live boots.
    [[ "$(cat /sys/class/dmi/id/product_name 2>/dev/null || true)" == "Lunara CI Preview" ]] || exit 0
    trap 'diagnostics' EXIT
    install -d -m 755 /run/lunara-preview
    rm -f /run/lunara-preview/desktop-captured
    local port=/dev/virtio-ports/org.lunara.preview
    if wait_for_phase "$STARTUP_TIMEOUT" "$CACHE" desktop_ready; then
        [[ -c "$port" ]] || { echo LUNARA_PREVIEW_CONTROL_MISSING; echo LUNARA_DESKTOP_FAILED; exit 1; }
        if ! awk '/^MemTotal:/ {total=$2} /^MemAvailable:/ {available=$2}
            END {
                if (total <= 0 || available <= 0 || available > total) exit 1
                printf "LUNARA_PREVIEW_MEMORY total_kib=%d available_kib=%d\n", total, available
            }' /proc/meminfo; then
            echo LUNARA_DESKTOP_FAILED
            exit 1
        fi
        if [[ "$(cat "$CACHE/lunara-appearance-ready" 2>/dev/null || true)" != "dark-light-dark" ]]; then
            fail_preview appearance 2
        fi
        echo LUNARA_APPEARANCE_PORTAL_OK dark-light-dark
        echo LUNARA_DESKTOP_READY
    else
        fail_preview desktop-ready "$?"
    fi
    if timeout 65 bash -c 'IFS= read -r command < "$1" && [[ "$command" == desktop-captured ]]' _ "$port"; then
        echo LUNARA_DESKTOP_CAPTURE_ACKED
    else
        echo "LUNARA_PREVIEW_CAPTURE_ACK_FAILED status=$?"
        echo LUNARA_DESKTOP_FAILED
        exit 1
    fi
    touch /run/lunara-preview/desktop-captured
    if wait_for_phase "$SETTINGS_TIMEOUT" "$CACHE" settings_ready; then
        echo LUNARA_SETTINGS_READY
    else
        fail_preview settings-ready "$?"
    fi
}

if [[ ${BASH_SOURCE[0]} == "$0" ]]; then
    set -euo pipefail
    main
fi
