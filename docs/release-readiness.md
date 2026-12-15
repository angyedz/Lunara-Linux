# Release evidence checklist

This is a development check, not an instruction to publish or a stamp of
approval. Start with the exact candidate from `git rev-parse HEAD`. Record
the tested ISO's SHA-256, workflow/job/artifact links, and observed outcomes.
Do not recycle results from a different commit or a different ISO.

Create an evidence JSON like this, replacing the placeholder with the full
candidate SHA:

```json
{"schema":1,"candidate":"<40-character SHA>","checks":{},"known_limits":["Development fixture; no approved release."]}
```

For each observed result add a check from the report, with `status` (pass or
fail), `scope`, `source`, `ref`, `commit` and `detail`. The reference is
`gh:run/123/job/456` or `gh:run/123/artifact/456` for GitHub Actions, or
`hardware:test-123` for a manual hardware report. Include the tested ISO digest
in image-related details and preserve the original logs. For an unavailable
check, leave it out or give only `status` (blocked or not_run) and `detail`.

```sh
python3 scripts/release-readiness.py evidence.json --commit "$(git rev-parse HEAD)" --require-complete
```

Exit 1 is invalid input, 2 is incomplete, and 0 means the supplied records
are complete enough for manual review. The script does not fetch or attest
references and always reports `release_authorized: false`.

- Live BIOS, Live UEFI, and the KDE/Settings screenshots each show a live
  environment only. They do not prove installation.
- The separate installer workflow must use only its own verified test ISO
  and a fresh disposable file-backed disk. Require successful writes,
  reboot with ISO detached, and ordinary SDDM sign-in to KDE; a greeter or
  preflight alone does not count.
- For separately authorized hardware tests record device model, firmware,
  ISO digest and observed result. UEFI boot and Secure Boot are distinct
  checks. Ordinary OVMF or a signed APT test cannot prove Secure Boot.
- Record signed APT updating and LMR update/rollback independently on
  temporary test setups. Do not deploy production keys or feeds.
- Open each cited artifact or report, confirm its provenance and read known
  limits before making any claim. Public release requires separate approval.

## Records that need structured facts

- `installer_qemu_offline_install`: `virtual_nic_count: 0`,
  `required_network_steps: false`, `iso_detached_before_reboot: true`, and
  `ordinary_desktop_login: true`.
- `installer_qemu_failure_paths`: record `missing_or_corrupt_payload`,
  `required_network_unavailable` (an explicitly network-required branch),
  `insufficient_disk_space`, and `installed_target_unbootable`. Every outcome
  needs a nonzero `exit_code`, `success_reported: false`, and a useful
  `diagnostic`. That last scenario refers to the verified two-boot harness
  rejecting an unbootable result, not an installer predicting a future boot.
- `installer_qemu_2g_claim`: record the offline facts, `memory_mib: 2048`,
  measured `peak_ram_mib` and `peak_swap_mib`, and the tested `swap_policy`.
  This is evidence for one VM configuration, not minimum physical hardware.
- `installed_nvidia_claim`: require installed hardware, the NVIDIA GPU model,
  driver version and session type, with separately observed normal and
  safe-graphics desktops. QEMU cannot stand in for the named hardware.

The last two rows are optional unless making those claims. A missing row is
`not_run`, not a pass. See [quality gates](release-quality-gates.md).
