# Calamares prototype: welcome UI only

This slice is not an installer and is not included in the live or desktop
images. The only configured module is the packaged `welcome` view. Navigation
is disabled and there is no execution phase, partitioning module, or disk to
select. The fixture lets us check the package, config lookup, and actual Qt
window separately before enabling any installation jobs.

[Ubuntu Resolute's source index](https://packages.ubuntu.com/source/resolute/calamares)
lists Calamares 3.3.14; the [Kubuntu configuration package](https://packages.ubuntu.com/resolute/calamares-settings-kubuntu)
shows a maintained KDE integration on the same base. Lunara's preview uses
its own config, branding and repository logo. It does not import the Kubuntu
settings package, installer scripts, or art. The `--config DIRECTORY` argument
and window's branding behavior are defined in the
[3.3.14 manual](https://github.com/calamares/calamares/blob/v3.3.14/man/calamares.8)
and [3.3.14 window source](https://github.com/calamares/calamares/blob/v3.3.14/src/calamares/CalamaresWindow.cpp).

## Reproduce the welcome fixture

Run `bash installer/calamares-preview/run.sh` with Docker, or dispatch the
**Calamares welcome UI fixture** workflow. Building the temporary image
fetches the Ubuntu package with APT. The runtime has no network, passed-through
devices, host mounts or extra capabilities. Its root filesystem is read-only
and only its temporary filesystems are writable. It refuses to open Calamares
if a block device is present. Success means the packaged application loaded
the Lunara config and mapped its branded window on the isolated X server. It
does not mean an installation took place. Only diagnostics are published by
the workflow.

The runner announces each startup stage. It separately bounds and verifies
the Xvfb display, local D-Bus session and Calamares window, then stops the
child process groups and publishes their log tails. The host also enforces a
110-second container runtime limit and removes only its own named fixture
container on failure.

## Next guest-only install milestone

Keep the existing read-only UEFI preflight separate. Add a dedicated write-test
image only after the actual intended installer steps can complete:

1. Require both the `Lunara CI Install Test` SMBIOS marker and
   `lunara.installer=calamares-test` in the boot command line. In that UEFI
   live guest, revalidate that the sole disk is the labeled, fresh
   `/dev/vda` fixture (`lunara-install-ci`), not mounted, with no child
   partitions or detectable signatures. The host must enforce a newly created
   file-backed disk; no existing disks or passthrough. Require an explicit
   install-test opt-in. The separate write-only GRUB entry will be
   `Lunara installer write test` (hotkey `i`).
2. In that disposable VM only, exercise GPT with an EFI System Partition and
   an ext4 root, verify target mounts, unpack Lunara's root filesystem, and
   generate fstab from verified partition UUIDs. The current live squashfs
   omits `/boot`; provision the kernel matching the installed package state
   and generate the installed initramfs before installing UEFI GRUB.
3. Create and verify a regular test user and installed identity; remove
   Casper/live autologin and test-media launch services from the target.
   Verify the ESP, fstab and installed kernel before reporting that the disk
   was written. Do not copy the live kernel command line into GRUB.
4. Only after a completed target write, emit `LUNARA_INSTALL_TEST_WRITTEN` and
   cleanly power off. Reboot in QEMU from the target disk **without any ISO**
   and check that root is the installed filesystem, not Casper overlay.
   The installed guest may emit `LUNARA_INSTALLED_BOOT_OK` only after that
   evidence. The welcome-only fixture emits neither marker.

Keep physical disks, dual boot, encryption, Secure Boot and production images
outside the initial milestone.
