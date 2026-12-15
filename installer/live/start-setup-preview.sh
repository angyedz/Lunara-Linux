#!/bin/bash
set -euo pipefail
cmdline=" $(cat /proc/cmdline) "
[[ "$cmdline" == *" boot=casper "* && "$cmdline" == *" lunara.install=graphical "* ]] || exit 0
# The normal live entry never elevates privileges or loads the VM write profile.
if [[ $(id -u) == 0 ]]; then
    printf '%s\n' 'Refusing to start the Calamares preview as root.' >&2
    exit 1
fi
exec /usr/bin/calamares --config /usr/share/lunara/calamares-live
