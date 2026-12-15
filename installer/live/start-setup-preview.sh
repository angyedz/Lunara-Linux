#!/bin/bash
set -euo pipefail
cmdline=" $(cat /proc/cmdline) "
[[ "$cmdline" == *" boot=casper "* && "$cmdline" == *" lunara.install=graphical "* ]] || exit 0
exec /usr/bin/lunara-installer-preview
