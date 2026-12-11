# Disposable VM installer preflight

Lunara's current image is a **live preview**, not an installer. It boots
Casper from a squashfs with GRUB. It has no installed-system filesystem,
bootloader setup, user creation, persistent networking provisioning, or
installation/rollback contract. A successful live boot is not an installation
test.

The development tool `scripts/lunara-installer-preflight.py` is read-only and
isn't included in ordinary images. Use it from test media in a purpose-built
UEFI QEMU VM with a newly created file-backed VirtIO disk. Never attach a raw
host disk, an existing VM disk, a host partition, or writable host shares.
The guest cannot independently prove that its VirtIO disk is disposable; the
launch setup must enforce it. A suitable QEMU fixture sets SMBIOS system
product to `Lunara Installer CI`, attaches only the new disk with serial
`lunara-install-ci` (at least 12 GiB), and appends
`lunara.installer=preflight` to the live kernel command line.

In that VM only, run:

```sh
sudo python3 scripts/lunara-installer-preflight.py --disposable-vm
```

The check requires a Casper live overlay and the single, labeled `/dev/vda`
disk. It refuses unexpected disks, partitions, mounts and detected filesystem
signatures. A `"result": "preflight-ok"` JSON response means that the
fixture passed these checks, not that the disk is wiped, safe to repurpose, or
that anything was installed. Neither failure nor success writes to the disk.

Future installer milestones are a guest-only, explicit destructive opt-in;
partitioning and mounting a new file-backed fixture; configuration and GRUB
installation; and reboot from that disk with the live media removed. An
installer should not be deemed functional before that reboot is verified.

## Repeatable CI fixture

Use the separate **Installer preflight VM** workflow or build and test locally
with the same dependencies as the normal ISO build, plus QEMU image utilities:

```sh
sudo bash scripts/build-iso.sh installer-preflight
python3 tests/installer-preflight-vm.py \
  dist/installer-preflight/lunara-installer-preflight-amd64.iso \
  out/installer-preflight
```

This profile enables only the test service and a GRUB entry with the preflight
option. It writes under `dist/installer-preflight/`, not the normal image
paths. QEMU receives read-only media and firmware, temporary UEFI variables,
and one new sparse file as its disk. The guest has no network or host shares.
The harness requires the guest's JSON success marker and a normal VM exit, then
compares disk contents to an untouched blank reference. Only logs and the JSON
report are uploaded by CI, never this test ISO.

## Installer framework decision

Use **Calamares with a Lunara-owned configuration** for the first installer
prototype, rather than maintaining a custom partitioning and bootstrap engine.
The [Ubuntu 26.04 archive](https://packages.ubuntu.com/resolute/calamares-settings-kubuntu)
provides the Kubuntu Calamares settings for the same base. Read them as a
reference for Qt/KDE and Ubuntu integration, not as the settings to ship:
they depend on shared Ubuntu Calamares settings and carry Kubuntu branding.
[Upstream Calamares settings](https://github.com/calamares/calamares/blob/calamares/settings.conf)
already describe the partition, mount, unpack, user, fstab and bootloader
stages. Its [unpackfs module](https://github.com/calamares/calamares/blob/calamares/src/modules/unpackfs/main.py)
supports squashfs, which fits Lunara's image layout.

Do not just unpack the current squashfs and call it installed. The build
excludes `/boot` from that squashfs and puts the live kernel and initramfs
on the ISO separately. A Lunara-specific prototype must provision the matching
installed kernel, regenerate the installed initramfs, set up UEFI boot and
fstab, create a regular user, and remove Casper/autologin and all CI-only units
from the installed target. Start with one disposable UEFI disk, GPT plus
ext4 and an EFI system partition. Keep physical disks, dual boot, encryption
and Secure Boot outside the first VM milestone. Don't mark this installed
until QEMU successfully reboots from the resulting disk without the ISO.

The same development workflow also boots with a second fresh fixture disk.
It requires the guest to see both named VirtIO disks and refuse the target
selection. The harness compares both disk files to their own untouched
reference, including the sentinel on the additional disk. This proves
refusal in this VM case; it is not partition or dual-boot qualification.
