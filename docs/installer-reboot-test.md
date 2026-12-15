# Development-only installer disk-reboot test

This host harness is not wired into the normal ISO build or CI. It is not
an installer and passing its host-side tests does not establish that Lunara
can be installed. It requires a separately instrumented installer **write
test ISO** with the guest behavior below; the read-only preflight ISO and
normal Desktop preview are not valid substitutes.

On an unprivileged Linux host with `qemu-system-x86_64`, `qemu-img`, Linux
seccomp support and the standard non-Secure-Boot Ubuntu OVMF 4M firmware
files, run:

```sh
python3 tests/installer-reboot-vm.py /path/to/installer-write-test.iso ./new-output-directory \
  --expected-sha256 "$EXPECTED_INSTALLER_ISO_SHA256"
```

The test uses software emulation, 3 GiB VM memory and two guest CPUs.
Allow space under `/tmp` for one 16 GiB disk image (sparse initially, but it
can grow during installation). The output directory must not already
exist. The output retains bounded serial logs and, only on success, a
JSON report. The temporary firmware variables, disk and blank reference
are discarded even on failure. There is no existing-disk option: use
only a trusted project test ISO and do not run this command with sudo.

The first QEMU boot receives an exclusively created raw disk as its only
writable guest drive, a private OVMF variables copy, and a verified ordinary
ISO file passed read-only. No host disk or USB passthrough, filesystem share,
virtual network interface, or monitor is configured. The harness selects
the dedicated serial GRUB entry `Lunara installer write test` with hotkey
`i`; that entry must pass `lunara.installer=calamares-test`. The guest may
only target its 16 GiB `/dev/vda`, whose serial is `lunara-install-ci`,
and only when the SMBIOS product is `Lunara CI Install Test`. It must emit
`LUNARA_INSTALL_TEST_WRITTEN` on its own serial line only after installation
has finished and the filesystems have been flushed, then power off.

The host rejects a still-blank disk even if the live guest emitted the
expected marker. The second QEMU process receives the same disk and
OVMF variables but **no ISO, optical device, or ISO file descriptor**.
The installed root must confirm it booted from the VM disk (not the live
environment), emit `LUNARA_INSTALLED_BOOT_OK` on a separate line, then power
off. The host rejects a marker from the wrong phase, duplicates and any
`LUNARA_INSTALL_TEST_REFUSED`, `LUNARA_INSTALL_TEST_FAILED` or
`LUNARA_INSTALLED_BOOT_FAILED` marker. The guest write test is not a
hardware, Secure Boot or user-facing installer qualification.

Provide the SHA-256 recorded by the trusted fixture build, not a checksum you
recompute from an unknown input. The harness checks the exact read-only file
descriptor QEMU will receive, before creating a guest disk or starting either
VM, and includes the digest and byte size in the successful two-boot report.
This is transfer-integrity evidence, not proof of authenticity or installation.

## Post-write witness (not wired into the installer)

`installer/calamares-write/postwrite-check.py` is a read-only witness for a
future native Calamares write sequence. In the exact admitted VM it rechecks the
live media and verifies that the mounted ext4 root and vfat ESP are distinct
partitions of the one fixture disk, with matching UUIDs in the installed
`fstab`. It also checks matching kernel/initramfs and a complete GRUB menu
stanza, the x86-64 EFI application header, and the absence of known Live-only
units. The current native prewrite job **still refuses writes**. Neither passing
the synthetic tests nor a future witness result is authorization to write,
Secure Boot evidence, or proof of a disk-only boot. No production or real-disk
execution uses this file.

## Follow-up before enabling reuse of an EFI System Partition

This is separate from the first offline installation on an empty virtual
disk. In file-backed QEMU, test an existing FAT EFI System Partition that
passes the capacity rule but has less writable space than the exact boot
files require. Show available and required space before any disk write and
keep the disk unchanged on refusal. On a roomy control, keep a sentinel under
an unrelated EFI vendor directory and verify both that sentinel and the
installed-system boot. See [CachyOS Calamares #270](https://github.com/CachyOS/cachyos-calamares/issues/270)
for the motivating bug report.
