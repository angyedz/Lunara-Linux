# Architecture

## Foundation

- Ubuntu 26.04 LTS (resolute), amd64; Ubuntu archive, updates and security pockets only.
- APT/dpkg, Ubuntu generic Linux kernel, systemd, NetworkManager. Netplan delegates desktop networking to NetworkManager, following the [Ubuntu desktop renderer configuration](https://netplan.readthedocs.io/en/stable/nm-all/).
- Explicit minimal package list; no full desktop metapackage or snapd.
- mmdebstrap for rootfs construction, Ubuntu Casper for live boot, SquashFS and GRUB for ISO construction.
- Upstream security updates remain enabled. Package versions are captured in a manifest; bit-for-bit reproducibility is not yet established.

## Desktop preview

The desktop preview uses KDE Plasma, KWin X11, Qt 6 and QML. Prefer existing extension points to forks. Lunara UI is a planned reusable UI library based on standard Qt/KDE facilities; LingmoUI is a design/architecture reference, not a dependency. Raye Linux, BigLinux and AeroThemePlasma are reference projects, not bundled dependencies. Branded settings and process-monitoring applications should use existing system APIs.

## Build and verification

Builds produce either a console-only base image or a KDE desktop preview. GRUB offers normal live boot and a diagnostic boot entry. QEMU must demonstrate actual live-root startup and local package/network checks on BIOS and UEFI. The smoke check is not an internet connectivity test or hardware compatibility certification. The desktop workflow separately verifies a graphical X11 session. Secure Boot and installation remain future work.

## Upstream references

- https://manpages.ubuntu.com/manpages/noble/man1/mmdebstrap.1.html
- https://packages.ubuntu.com/resolute/casper
- https://help.ubuntu.com/community/MakeALiveCD/DVD/BootableFlashFromHarddiskInstall
- https://www.gnu.org/software/grub/manual/grub/grub.html
- https://github.com/LingmoOS/LingmoUI
- https://github.com/Raye-Linux/theme

Use upstream packages rather than copied implementation code. Preserve applicable license notices and source availability when distributing packages.

## Native OS and optional extension platform

The OS is conventional mutable Ubuntu: native APT/dpkg packages own the kernel,
networking, audio, graphics and desktop. No module registry is needed to boot or
update the base. Optional package profiles are simple installation selections,
not versioned modules or mandatory system components.

Lunara Module Runtime (LMR) manages independent .lmod service bundles in
/var/lib/lunara/modules, with persistent state, explicit activation, isolation,
inter-module dependencies and local code rollback. Native root extensions require
explicit trust. systemd drop-ins offer another controlled integration mechanism.
A module can depend on native packages without owning or replacing them.
LMR can expose versioned, declarative information to desktop applications without
loading third-party UI code. The first integration is the Extensions page in
Lunara Settings. Modules can add optional DEB compatibility bounds, checked
by LMR and against APT's plan when changing packages through lpkg.
An optional pinned publisher provides signed OTA updates for enrolled extensions.
APT still supplies base OS and security updates; LMR never replaces them.
See [lpkg design and limitations](../lpkg/README.md).
