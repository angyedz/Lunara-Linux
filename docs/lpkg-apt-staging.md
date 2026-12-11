# Stage a signed Lunara APT archive locally

This builds a flat archive from an existing `lunara-lpkg` DEB. It neither
creates a signing key nor publishes files or changes APT on the host. For a
rehearsal, use a throwaway OpenPGP key in a dedicated GPG home. Keep the
private key out of the archive and out of Git.

On a Debian or Ubuntu build host with `dpkg-dev`, `gzip`, `python3` and
`gnupg` installed:

```sh
make deb
SOURCE_DATE_EPOCH="$(date -u +%s)" bash scripts/stage-lpkg-apt.sh \
  dist/lunara-lpkg.deb dist/apt-staged "$TEST_GNUPGHOME" "$TEST_FINGERPRINT"
```

The output path must not already exist. With identical package bytes,
timestamp and build tools, `Packages`, `Packages.gz` and `Release` are
reproducible; signatures need not be. Use a current release timestamp:
APT rejects expired metadata after seven days. The stage contains
`InRelease`, `Release`, `Release.gpg`, indexes, and the package; it does
not contain any signing keys.

In a disposable client, export and verify the intended **public** key
separately. Scope that key to the archive using `Signed-By`; never add it
to global APT trust. A future HTTPS endpoint would use a flat source
entry such as `deb [signed-by=/usr/share/keyrings/lunara.gpg]
https://example.invalid/lunara/ ./` on a single line. This example does
not point to a deployed service. Ubuntu remains the system package source.
