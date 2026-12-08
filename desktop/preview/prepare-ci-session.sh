#!/bin/bash
set -euo pipefail

# Disable idle locking only in the throwaway screenshot VM, before Plasma
# loads the live user's configuration. Ordinary boots keep Plasma defaults.
[[ "$(cat /sys/class/dmi/id/product_name 2>/dev/null || true)" == "Lunara CI Preview" ]] || exit 0
for key in Autolock LockOnResume; do
    runuser -u lunara -- kwriteconfig6 --file kscreenlockerrc         --group Daemon --key "$key" --type bool false
done
