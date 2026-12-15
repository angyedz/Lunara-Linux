# Development installer frontends

The desktop Live GRUB menu adds explicit graphical Setup Preview and TTY
entries. The normal KDE Live default and safe mode are unchanged. The TTY
entry is a normal unprivileged Lunara live shell, with
`lunara-install-plan` opening the terminal planner by request. The GUI
generates the same plan. Both currently plan only: no disk discovery,
partition changes, copying or bootloader registration. These Live entry
hooks are not added to the installed-system payload.

`installer/plan/plan.py --dry-run` prompts in a TTY, or accepts the same
four explicit choices noninteractively. `--validate-plan` validates bounded
JSON. Version 1 rejects arbitrary target device paths; defer selects nothing,
and the synthetic VirtIO fixture target is never marked observed or writable.
The JSON is not execution approval and does not go into the real disk-write
gate. There is no auto-select or fallback to the first drive.

LunaraBoot separately tests two native x86-64 UEFI chainloads, each on its
own explicit choice, and a missing-child error. The two real Live profiles
do not yet boot from LunaraBoot; GRUB still provides those entries while
the exact same-media EFI handoffs are wired. LunISO currently wraps the base
and installer-admission profiles and verifies their file outputs. The
first true install remains an offline disposable QEMU run followed by an
ordinary KDE login from the disk with the ISO removed.

Design references:

- [Archinstall #4342](https://github.com/archlinux/archinstall/issues/4342):
  disk-selection reporting motivates no implicit target and explicit validation.
- [Calamares integration #30](https://github.com/calamares/calamares-manjaro/issues/30):
  the reported mismatch between the reviewed bootloader choice and summary
  motivates a shared plan and separating planned from completed actions.
- [CachyOS Calamares #167](https://github.com/CachyOS/cachyos-calamares/issues/167):
  a generic connectivity test can give misleading results. The future base
  install must operate off the verified ISO, not interpret an unrelated ping
  as a requirement.
- [Archinstall #3976](https://github.com/archlinux/archinstall/issues/3976):
  the bootloader stage can fail separately. A success screen is not proof
  until the installed target reboots independently.

These are design lessons from reports, not claims about their present status.
