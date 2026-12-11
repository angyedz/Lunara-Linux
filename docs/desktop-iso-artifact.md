# Verify a Lunara Desktop ISO

In the Lunara repository, open the desired **QEMU desktop preview** GitHub
Actions run and download its `lunara-desktop-amd64` artifact. Extract the ZIP
before checking the ISO. This development image is not an installer and
does not support Secure Boot.

From the extracted artifact directory, verify the ISO hash:

```sh
sha256sum --check SHA256SUMS
```

For builds that include `desktop-iso-manifest.json`, the manifest also lists
the ISO's exact size in bytes, the package list's size and SHA-256, the
source repository and commit, and the GitHub Actions run ID and attempt.
Compare those source and run fields with the GitHub page you downloaded
from. From a checkout of the recorded source commit, run this check against
the extracted directory to verify the recorded files:

```sh
python3 scripts/desktop-iso-manifest.py verify /path/to/extracted-artifact
```

The manifest is generated after the desktop boot and screenshot checks
pass. It is unsigned build metadata, not a cryptographic attestation or
proof of authenticity on its own. Download the ZIP from a trusted Actions
run; a checksum from the same untrusted location cannot establish trust.

## Stage a local release candidate (no publication)

Confirm that the chosen desktop preview run succeeded, then copy its
repository, full commit SHA, run ID and attempt from trusted GitHub run
details. After extracting the artifact, create a local bundle:

```sh
python3 scripts/desktop-iso-manifest.py stage ./extracted-artifact ./preview-bundle \
  --repository angyedz/Lunara-Linux --commit "$SOURCE_COMMIT" \
  --run-id "$RUN_ID" --run-attempt "$RUN_ATTEMPT"
```

The destination must not exist; its parent directory must exist and have room
for a second copy of the ISO. Staging copies only the known input files,
validates the copy against the expected run and manifest, and
adds a short README and standalone verifier. If any check fails, no new
bundle directory is left behind. Staging is offline and does not create a
release, sign files, or establish that a run was trusted; the operator must
select the successful run independently.

```sh
cd preview-bundle
sha256sum --check SHA256SUMS
python3 desktop-iso-manifest.py verify .
```

The QEMU preview does not qualify real hardware. Test in a disposable VM
before trying a live boot on a physical machine.

## Package notice inventory

For a schema-2 manifest, `package-notices.tar.gz` comes from the same
built root filesystem as the ISO. The manifest includes its byte count
and SHA-256. It records source package identifiers and available notices,
including gaps, not source tarballs or a redistribution approval. Project
code and artwork are inventoried separately rather than inheriting
licenses from distribution packages. See [inventory format and limitations](package-notices.md). On CI, `stage --require-notices`
refuses a legacy bundle without a verified inventory. The standalone
verifier can still check older schema-1 bundles.
