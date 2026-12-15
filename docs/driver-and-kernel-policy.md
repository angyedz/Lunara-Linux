# Default kernel, recovery kernel and driver planning

The base and Live image are independent of proprietary GPU drivers and need no
network during a future installation from the verified media. The ISO keeps
one known Ubuntu kernel for an unambiguous casper payload. The installed system
is where a second tested kernel belongs; the ISO must not quietly pick one of
multiple kernel files.

For the installed system, prefer the newest **supported Ubuntu generic track
in Resolute's published release, updates or security pockets**. When HWE
resolves to a different supported image, make HWE the normal target and retain
Ubuntu's GA/LTS track as another explicit boot choice. If the two package names
resolve to the same image, report one kernel, not two. A previous independently
booted, still-supported installed ABI is the appropriate interim rollback;
a fresh system with no such ABI makes no fallback availability claim. Do not mix
Ubuntu releases, enable proposed, use a mainline build, or treat an OEM,
low-latency, or edge kernel as the generic default based only on its number.
See the [Ubuntu kernel lifecycle](https://ubuntu.com/kernel/lifecycle) and
[HWE reference](https://ubuntu.com/kernel/docs/reference/hwe-kernels/).

Driver selection is downstream of the **target kernel** choice. Use hardware
IDs and APT metadata from configured Ubuntu archives, not display names, a
hardcoded NVIDIA branch, or personal repositories. Prefer Ubuntu's signed
prebuilt module for the exact kernel ABI; treat unknown signing as unverified.
No automatic fallback to DKMS or unsigned downloads. If a MOK is ever needed,
make its separate enrollment explicit; never switch off Secure Boot, mark
enrollment done early, or imply this prototype supports Secure Boot. Preserve
a working kernel and driver across updates. Do not mark an update bootable
until the corresponding files, initramfs and modules are complete, and do
not remove the last known working kernel before a new one has booted.

Start hybrid Intel/AMD + NVIDIA and external GPUs conservatively; do not
rewrite global GPU policy or force early NVIDIA loading automatically. For
Wi-Fi distinguish detected PCI/USB device, bound module, firmware availability
and a visible network interface. An offline base image carries its authorized
standard firmware; if another package is unavailable offline, explain and defer
it without failing the base. Keep the driver recommendation separate from proof
that a particular desktop, network device or suspend/resume works.

The fixture-only driver planner at `installer/drivers/plan.py` accepts typed
facts on stdin. It will not read hardware, run APT, add sources, touch boot
options or install packages. Its proposed candidate is not authorization or a
signature verification. Actual inventory, APT provenance and user consent
belong to a future gated collector and installer execution stage.

## Evidence behind the checks

- [CachyOS #440](https://github.com/CachyOS/distribution/issues/440) reports
  modules missing after an update; [CachyOS kernel #1203](https://github.com/CachyOS/linux-cachyos/issues/1203)
  reports that a kernel-specific module change left other kernels without NVIDIA.
- [CachyOS settings #288](https://github.com/CachyOS/CachyOS-Settings/issues/288)
  reports hybrid graphics suspend trouble; [chwd #225](https://github.com/CachyOS/chwd/issues/225)
  reports an external GPU's early loading affecting boot.
- [CachyOS kernel #890](https://github.com/CachyOS/linux-cachyos/issues/890)
  reports a PCI-visible Wi-Fi adapter without a bound driver on one kernel.
- [Fedora Bugzilla #2440497](https://bugzilla.redhat.com/show_bug.cgi?id=2440497)
  describes an initramfs/module ordering failure; the report records a historic
  Fedora case, not a local reproduction or a claim about a current release.
- [Ubuntu 22.04 known issues](https://documentation.ubuntu.com/release-notes/22.04/#ubuntu-desktop)
  document historical offline NVIDIA and Broadcom signature limitations.
- The [Ubuntu NVIDIA guide](https://ubuntu.com/desktop/docs/en/latest/how-to/graphics/install-nvidia-drivers/)
  and [Ubuntu Secure Boot reference](https://documentation.ubuntu.com/security/security-features/platform-protections/secure-boot/)
  document Ubuntu's package and signature choices. These inform our policy,
  not proof that Lunara's installer already implements or passes them.

## Archive observation: 2026-12-15

The signed amd64 indexes from
[`resolute-updates`](https://archive.ubuntu.com/ubuntu/dists/resolute-updates/InRelease)
and [`resolute-security`](https://archive.ubuntu.com/ubuntu/dists/resolute-security/InRelease)
both resolved the GA and HWE image metapackages to
`linux-image-7.0.0-48-generic`. Do not pin this observed ABI: the official
pockets are updated. The separate `installer/plan/kernels.py` fixture CLI
rejects proposed/other suites, deduplicates GA/HWE aliases, and reports a
separate recovery record only when the supplied facts support it. It never
updates GRUB, marks packages for retention, or attests a boot. When designing
the actual retention step, protect the known-good image and module packages
from autoremove without freezing the kernel security update metapackages.

## Two-kernel NVIDIA regression

The schema-2 fixture extends the driver input (schema 1 is the original
single-ABI diagnostic) with `fallback_kernel`, `userspace_release`, and
`modules`. Each module record provides its `abi`, exact Ubuntu `package`,
upstream `release`, `provider`, and `signature`. Feed the resolved default
and fallback ABI from the kernel planner. Use the actual NVIDIA release
carried by the proposed binaries, not the Debian package revision or just
the driver series. [Ubuntu's troubleshooting guide](https://ubuntu.com/os/docs/latest/how-to/graphical-interface/gpu-drivers/troubleshoot-nvidia/#driver-library-version-mismatch-error)
documents what happens when the in-kernel and user-space versions diverge.

Require Ubuntu signed prebuilt modules for both selected ABIs and a full
release match with the same resolved userspace on each. A missing, older
point-release or unverified module defers the whole proposed NVIDIA change;
no distinct recovery ABI means defer too. Keep the existing working stack.
A future independently verified TTY/basic-graphics escape route must be
labeled as such, not as a working NVIDIA desktop. Matching fixture metadata
never proves an actual boot, working graphics, or permission to apply.

After the blank-disk first install, boot a hybrid-GPU LUKS fixture and verify
the unlock prompt is visible and usable on the actual display path before
KDE starts. Do not select the early display owner using chassis type alone.
[CachyOS chwd #270](https://github.com/CachyOS/chwd/issues/270) documents a
fixed upstream example.
