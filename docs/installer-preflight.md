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
