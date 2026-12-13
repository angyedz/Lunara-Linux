# Calamares disposable write-test admission

This slice does not launch Calamares, partition, mount, start a service, or
create a writable ISO. It builds on the verified read-only preflight and the
separate welcome-only UI, but cannot be mistaken for either an install or a
successful reboot. The plan in `installer/calamares-write/plan.json` is design
input, **not** a Calamares settings file or an enabled job sequence.

In a purpose-built, file-backed throwaway VM only, the future fixture can run
the following with both scripts from the checkout installed beside each other:

```sh
sudo python3 scripts/lunara-installer-write-gate.py --disposable-install-test --check-only
```

The check requires the separate SMBIOS string `Lunara CI Install Test`, the
distinct `lunara.installer=calamares-test` token, a real UEFI Casper boot
with overlay root, and a read-only ISO mounted as `/cdrom` from `/dev/sr0`.
It verifies the source payload's manifest, length, SHA-256, matching kernel
metadata and basic SquashFS header, then verifies that its only whole disk is
the fresh VirtIO fixture. It checks the block node's sysfs identity, serial
`lunara-install-ci`, mount/partition metadata, and the absence of a detected
signature. It still cannot attest that a disk is file-backed: the host must
create the file and must not expose any existing disks or passthrough devices.

`LUNARA_INSTALL_TEST_ADMISSION_OK` is readiness information, not an erase
approval. It is not reusable permission to write later: a real installer
must revalidate disk identity and use the exact checked target immediately
before its first destructive operation. Neither accepted nor rejected
checks mount, partition or modify the disk. The `WRITTEN` and disk-only
`BOOT_OK` markers are intentionally absent.

The candidate keys are documented in the pinned Calamares 3.3.14
[partition config](https://github.com/calamares/calamares/blob/v3.3.14/src/modules/partition/partition.conf),
[unpackfs config](https://github.com/calamares/calamares/blob/v3.3.14/src/modules/unpackfs/unpackfs.conf),
[initramfs config](https://github.com/calamares/calamares/blob/v3.3.14/src/modules/initramfs/initramfs.conf)
and [GRUB config interface](https://github.com/calamares/calamares/blob/v3.3.14/src/modules/bootloader/bootloader.conf).
They still need validation against the installed Ubuntu package in the guest.
The default partition choice is intentionally **none**; no automatic erase
or simulated click is configured.

The independent payload builder must provide `manifest.json`, `SHA256SUMS`
and `filesystem.squashfs` under `/cdrom/lunara-installer`. These local
checksums guard against an inconsistent fixture, not an untrusted ISO.
Before enabling install jobs, verify that the payload includes matching
kernel, initramfs and UEFI GRUB packages and that live Casper-only behavior
is absent. The intended jobs and separate verification steps cover mounted
root and ESP, UUID-based fstab, matching regenerated initramfs, a regular user,
and usable EFI GRUB. Only after target checks pass may the guest emit the
write marker; only a separate VM boot from the disk with the ISO removed may
emit the installed-system marker.

## Admission-only boot of the full payload

The development-only installer-admission profile packs the staged system
from the actual build root before adding any fixture-only admission
service. The dedicated workflow boots its ISO with OVMF, checks the guest
report against the host copy of the exact payload manifest, and compares
the sole new file-backed disk to an untouched reference after shutdown.
It archives only the report and diagnostics, never the test ISO. The
ordinary base and desktop profiles do not include this path. This test
does not invoke Calamares, create partitions, write the disk, or verify
that an installed system can reboot.

## Candidate native Calamares profile (execution still blocked)

The `installer/calamares-write/config/` tree now contains a separate
native-view fixture candidate: Welcome, Partition, Users and Summary.
Calamares settings use `prompt-install: true`, no preselected partition
action, no manual partitioning, GPT/ext4, no swap/encryption, and no
network requirement. The regular fixture account is `lunara-install`;
the disposable, networkless test's dummy password is `lunaraci2026`,
to be entered manually through the normal Users form later. Never use
that password on a physical or connected system.

The only current execution job is `lunara-fixture-prewrite`. It validates
the native Users module's username and autologin selections, reruns the
read-only gate after the final confirmation, and requires an exact
16 GiB admission for `/dev/vda`. Even a valid report results in a deliberate
refusal: **no partition, mount, unpack, accounts or bootloader job is
enqueued**. There is no writable ISO profile for these candidate files.

The candidate also supplies configuration for future native `unpackfs`,
`initramfs` and `bootloader` jobs. Before enabling their sequence, validate
the installed Ubuntu Calamares module descriptors and exact disk selection;
then, after native partition/mount and before unpacking, attest that the
mounted root and ESP belong only to the fixture disk. A later custom
finalization job must use Calamares' verified `rootMountPoint` after the
bootloader and before unmount: install the installed-only greeter/probe
hooks there (not in the live root), pass the installed test kernel token,
verify installed artifacts, and keep normal SDDM login. Only after native
installation and unmount finish may the write fixture emit a success
marker; none is emitted by this candidate.

The configuration uses Calamares' native
[show/exec ordering](https://github.com/calamares/calamares/blob/v3.3.14/settings.conf)
and [Python job interface](https://github.com/calamares/calamares/blob/v3.3.14/src/modules/dummypython/main.py).
A passing configuration or job-contract test does not verify actual disk
writes or boot from the installed disk.

### Run the actual profile without a disk

On a Linux host with Docker, use the diskless fixture launcher:

```sh
bash installer/calamares-preview/run.sh prewrite
```

It builds the real Ubuntu 26.04 Calamares package, then starts the native
pre-write config inside a read-only container with no network, no block
devices and all capabilities dropped. It passes only if the distinct
pre-write window is mapped, Calamares loaded Welcome, Partition, Users and
Summary, and its normal module loader initialized the complete sequence.
This verifies that the profile loads; it never drives the Install button,
executes a job, writes a disk, or starts an installed system. CI runs this
as a separate job alongside the original welcome-only fixture.
