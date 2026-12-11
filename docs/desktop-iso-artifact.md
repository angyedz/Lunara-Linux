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
the extracted directory to verify both files:

```sh
python3 scripts/desktop-iso-manifest.py verify /path/to/extracted-artifact
```

The manifest is generated after the desktop boot and screenshot checks
pass. It is unsigned build metadata, not a cryptographic attestation or
proof of authenticity on its own. Download the ZIP from a trusted Actions
run; a checksum from the same untrusted location cannot establish trust.
