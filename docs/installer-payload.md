# Stage a test installer payload without touching a disk

The normal live ISO excludes the rootfs's boot directory from its SquashFS
because Casper starts its kernel and initramfs from the ISO. This staging
command instead takes a quiescent, already unmounted **build** root
filesystem, keeps the matching versioned kernel and initramfs in the archive,
and excludes known Lunara live-preview services, autologin and volatile state.

Do not use a running system or a personal filesystem as the input. This
is a developer tool, not a secret scanner or an installer. It reads the
rootfs in place but neither mounts a filesystem nor opens a block device.
Use an operator-controlled output parent on ordinary build storage.

    python3 scripts/stage-installer-payload.py --check-source ROOTFS
    SOURCE_DATE_EPOCH=1700000000 python3 scripts/stage-installer-payload.py ROOTFS NEW_OUTPUT
    (cd NEW_OUTPUT && sha256sum --check SHA256SUMS)

Set the timestamp to the intended build timestamp. Archive the same
source with the same tool versions and timestamp to compare bytes. The
builder rejects missing kernel/initramfs, nested mounts, a persistent
machine ID, identified private state and unsafe entries. After creating
the archive with squashfs-tools it reads the two archived boot files
back and compares their hashes to the source files.

The stage contains filesystem.squashfs, SHA256SUMS and manifest.json.
A future test-only ISO may place these three in /lunara-installer/ for
the disposable-guest gate. Staging does not change ordinary live ISOs,
partition a disk, configure fstab, set up UEFI/GRUB, regenerate the
installed initramfs or create an account. Do not treat the payload as
bootable until the disk-only QEMU reboot test passes.

For the disposable admission ISO, `--require-desktop` checks the real
Plasma X11, KWin and SDDM files, requires the regular SDDM graphical
login target, and rejects Lunara live autologin overrides. The builder
reads the desktop files back from the SquashFS and compares their hashes
as it already does for the kernel and initramfs. The admission ISO itself
boots to text mode; its test remains read-only. This verifies contents,
not disk installation or an actual KDE login from an installed system.
