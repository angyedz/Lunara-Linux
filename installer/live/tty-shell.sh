#!/bin/sh
# The Live terminal is useful only on tty1 under the dedicated Casper entry.
set -eu
set -f

allow_live_tty() {
    boot_seen=false
    mode_seen=false
    for argument do
        case "$argument" in
            boot=casper) [ "$boot_seen" = false ] || return 1; boot_seen=true ;;
            boot=*) return 1 ;;
            lunara.install=tty) [ "$mode_seen" = false ] || return 1; mode_seen=true ;;
            lunara.install=*) return 1 ;;
        esac
    done
    [ "$boot_seen" = true ] && [ "$mode_seen" = true ]
}

refuse() {
    printf 'Lunara Live terminal refused: %s\n' "$1" >&2
    exit 64
}

uid=$(/usr/bin/id -u)
[ "$uid" -ne 0 ] && [ "$(/usr/bin/id -un)" = lunara ] || refuse 'expected the regular Live account'
[ "$(/usr/bin/tty || true)" = /dev/tty1 ] || refuse 'expected the dedicated tty1'
IFS= read -r cmdline < /proc/cmdline || refuse 'could not read boot mode'
# Word splitting is intentional; the cmdline is data, never shell code.
# Globbing is disabled above so literal tokens cannot expand to filenames.
allow_live_tty $cmdline || refuse 'expected one Casper tty-mode marker'
printf '\nLunara live shell. Run lunara-install-plan for a read-only setup plan.\n\n'
unset BASH_ENV ENV PROMPT_COMMAND
exec /bin/bash --login --noprofile --norc -i
