# The dedicated Live tty uses a normal unprivileged shell, not a root rescue shell.
if [ "$(tty 2>/dev/null || true)" = /dev/tty1 ]; then
    case " $(cat /proc/cmdline) " in
        *" boot=casper "*) case " $(cat /proc/cmdline) " in
            *" lunara.install=tty "*) printf '\nLunara live shell. Run lunara-install-plan for a read-only setup plan.\n\n' ;;
        esac ;;
    esac
fi
