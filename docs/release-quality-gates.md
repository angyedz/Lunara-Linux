# What must be true before releasing a Lunara installer

These are acceptance gates, not claims about the current preview. Absent evidence
means **not tested**. Record the candidate commit and exact ISO digest for
every image test. Keep failures and the logs that establish them.

| Gate | Evidence before release |
| --- | --- |
| Offline base installation | Install only from the verified ISO on a fresh, disposable UEFI QEMU file disk, with no network. No required package may depend on a mirror being reachable during installation. A separately selected online add-on must make its network requirement explicit and must not silently change the base. |
| Honest installer outcomes | Missing or corrupt required payload, low space, and an installation-stage failure must stop the relevant operation, explain the cause, and never reach the completion screen. Verify cancellation before writing leaves the target unchanged; separately test that adjacent disks are preserved. A mirror timeout is not a successful package operation. |
| Actually installed | Require successful install, exit, remove the ISO, boot from that disk, and sign in to a visible KDE session as an ordinary user. A progress bar, greeter, Live desktop, or a marker alone is not enough. Keep admission, write, boot, and login evidence separate. |
| RAM and graphics | Measure peak RAM and swap policy during the full installation, not at idle. Test the lowest amount claimed through disk-only boot and sign-in; keep any lower untested amount out of the requirements. Test normal and safe-graphics boot separately on a specifically authorized NVIDIA device before claiming those paths work. A generic QEMU GPU is not that evidence. |
| Kernel and materials | Record exact binary and source package versions and the matching sources for the shipped Ubuntu kernel and dependencies. Keep license notices, source delivery information where required, and provenance for each bundled font, icon, avatar, and wallpaper. Prefer original assets; do not ship ones with unknown permissions. Identify any changes to upstream rather than calling upstream code ours. A notice inventory alone is not proof of source availability. |
| Interface and update quality | Review language and labels, keyboard focus, scale and asset edges on light and dark backgrounds. Keep updates through APT and report real exit status. Check interrupted online operations on temporary test setups; no catch-and-continue path may report success when a required step failed. |

The existing [development release evidence checker](release-readiness.md)
validates reported evidence, not the underlying records, and never authorizes
publication. Live builds and QEMU proofs are not a physical-hardware release
test. Do not write to a physical disk or use anyone's computer without separate
authorization.
