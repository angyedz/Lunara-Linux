# Development installer frontends

The graphical installation engine is Calamares. The desktop Live GRUB
menu offers a branded, show-only Calamares preview (`g`) and a TTY entry
(`t`), without changing the normal KDE Live default or safe mode. The
Calamares Live profile runs as the normal live user, has no execution phase,
and is not the separately guarded installer fixture. The TTY entry is a
normal unprivileged shell with `lunara-install-plan` available. Earlier Qt
plan screens remain a development test frontend for the plan schema, not
the graphical installer and not shipped in the Live image.

The actual Calamares installation profile still needs tested native jobs
behind the guarded VM-only contract. Do not copy that profile into a
normal Live ISO or count the preview as installation. Neither Live hook is
added to the installed-system payload.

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

## Same-image native EFI verification

The optional development test keeps the regular BIOS/UEFI Desktop image
untouched. It extracts the already verified live payload, pins the LunISO and
LunaraBoot source commits, and builds a separate unsigned optical image for
OVMF only. The native menu has to boot each real Live mode in a diskless VM:
a visible Calamares welcome for graphical mode, and an ordinary TTY login
that runs the read-only planner for terminal mode. Output from the separate
synthetic EFI fixture is not accepted as Linux boot evidence. An uploaded
`-unverified` image remains a development artifact and neither route counts
as installation.
