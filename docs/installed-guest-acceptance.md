# Disposable installed KDE acceptance probe

This is a read-only guest-side check for the second QEMU boot, not an
installer, login automation or proof that disk installation works. It is
not wired into an ISO or service yet and modifies no block devices.

Only a future installer write-test fixture should include this probe. That
fixture stages `installer/installed-test/check.py` as a root-owned program
and copies `desktop/preview/verify-x11.py` to
`/usr/lib/lunara/installed-test-verify-x11`. It must not enable the normal
live image's desktop autologin, Casper session or preflight services.
The installed bootloader supplies `lunara.installer=installed-test` and
the host QEMU harness supplies `Lunara CI Install Test` as the SMBIOS
product, the single file-backed VirtIO disk, and no optical drive on the
second boot.

From a root-only fixture service with serial-visible output, run:

```sh
python3 /usr/lib/lunara/installed-test-check.py --disposable-installed-test
```

The check requires genuine UEFI, the exact 16 GiB VirtIO fixture with GPT,
ext4 root and a separately mounted vfat EFI System Partition on the same
disk. It rejects live optical media, Casper parameters, configured SDDM
autologin, and greeter, remote or autologin sessions. The fixture must
provide an ordinary account named `lunara-install`; the host still needs
to log it in through regular SDDM input and choose Plasma X11. The checker
waits for logind to report an active local SDDM session, and verifies a
mapped KDE panel on the matching display as that non-root user. It does
not infer a successful login from a running process alone.

Only the confirmed state emits `LUNARA_INSTALLED_BOOT_OK`; refusal emits
`LUNARA_INSTALLED_BOOT_FAILED`. The future service, not this checker,
powers off after the marker. In particular, the existing host reboot
harness does not yet enter login credentials or drive a graphical
greeter. No actual installed boot is claimed by this slice.
