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
python3 /usr/lib/lunara/installed-test/check.py --disposable-installed-test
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
`LUNARA_INSTALLED_BOOT_FAILED`. The fixture service, not this checker, powers off after the marker.
The host can drive login as described below, but these pieces are not yet
wired into an installer image and no actual installed boot is claimed.


## Greeter handshake for a future write fixture

The host now waits for the exact serial line `LUNARA_INSTALLED_GREETER_READY`
on the disk-only QEMU launch. It sends a fixture-only password followed by
Return through a private local QMP socket. It does not expose a TCP monitor,
mount the original ISO, send keys before readiness, or bypass SDDM/PAM.

Stage `greeter/` into `/usr/share/sddm/themes/lunara-installed-test/`, the
test config into `/etc/sddm.conf.d/99-lunara-installed-test.conf`, and the two
Python entry points into `/usr/lib/lunara/installed-test/` together. Stage
`probe.service` as `lunara-installed-test.service` and enable it only inside
the mounted disposable installed root. Keep the existing panel helper at
`/usr/lib/lunara/installed-test-verify-x11`. Do not stage any of these in
normal live or installed images.

The test theme declares readiness only for its visible, active and
password-focused greeter with the real Plasma X11 session selected. A root
probe validates the installed VM identity, disks and SDDM configuration,
then checks the current boot journal for that message from the SDDM service
account and expected greeter executable before relaying exactly one serial
line. Only afterward can the session checker assert a mapped desktop panel.
Qt/journal delivery and full two-boot behavior still require the real
write-test VM; unit tests do not stand in for either.
