# Lunara Atomic Core (experimental)

This branch extends Desktop Preview without replacing the existing Live ISO build.
The first milestone is a disposable amd64 UEFI VM disk: Ubuntu 26.04 LTS, mkosi,
systemd-boot/UKI, EROFS root with dm-verity, and a separate writable ext4 /var.
No Btrfs. The image is not an installer or a production OS.

## Build / test

On an Ubuntu 26.04 amd64 host with mkosi, systemd-repart, systemd-ukify,
systemd-boot-efi, erofs-utils, cryptsetup-bin, dosfstools, mtools and QEMU/OVMF:

    cd atomic
    sudo mkosi summary
    sudo mkosi build

The output should be dist/lunara-atomic.raw. Boot only in a disposable UEFI VM.
The smoke service prints LUNARA_ATOMIC_SMOKE_OK after testing the read-only
EROFS root, verity mapper and writable ext4 /var. CI must see that marker;
building the file alone does not count as success.

This initial image is single-slot and has no Secure Boot trust chain. A hash
tree without a trusted UKI is not authenticated boot. No user password,
production signing keys, real disk installation or network update source is
configured.

## Roadmap and acceptance gates

1. UEFI boot and read-only root, persistent state, hash verification.
2. Add equal-size A/B root and verity slots, version-paired UKIs and signed
   sysupdate manifests; test successful update, corrupt image rejection,
   failed boot fallback and persistent state across both versions.
3. lpkg: APT dependency resolution in a build environment, version-matched
   sysext for allowlisted packages; arbitrary DEBs and maintainer scripts
   require a separately designed system transaction, never host apt writes.
4. lforge: isolated rootless environments; preserve Veyra's project
   configuration workflow. l-dri: hardware diagnostics and version-matched
   driver extensions. Recovery: independent UKI with safe read-only diagnostics.
5. Integrate the existing KDE/Qt applications, Developer Mode, and installer
   only after the preceding QEMU gates. Developer Mode must explicitly
   disclose when it weakens integrity guarantees.

Design references: https://github.com/systemd/mkosi/blob/main/docs/root-verity.md
and https://github.com/systemd/particleos . The configuration is new and
has not yet passed a boot test.
