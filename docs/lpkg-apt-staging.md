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

## Rehearse a separate source and its package policy

`bash scripts/test-staged-apt.sh dist/lunara-lpkg.deb` also exercises an
isolated APT configuration with two separate deb822 `.sources` files and two
different `Signed-By` keys. Its local Ubuntu fixture is a stand-in, not an
Ubuntu mirror. It deliberately publishes two empty `bash` fixture packages:
without preferences the higher Lunara version wins, but with preferences
APT selects Ubuntu's version and still selects `lunara-lpkg` from Lunara.
Nothing is installed, and the host's sources, trust, and package database are
not used by the test.

For an approved future HTTPS deployment, add a separate Lunara source
rather than replacing Ubuntu's existing sources. For example, with the
archive URL and verified signing key supplied by the release operator:

```text
Types: deb
URIs: https://packages.example.invalid/lunara/
Suites: ./
Signed-By: /usr/share/keyrings/lunara-archive-keyring.gpg
```

A dedicated key limits who can authenticate this source; it does not, by
itself, prevent that source from supplying a package named `bash`. Add a
separate APT preferences file scoped to the approved archive hostname:

```text
Package: lunara-lpkg
Pin: origin "packages.example.invalid"
Pin-Priority: 500

Package: *
Pin: origin "packages.example.invalid"
Pin-Priority: -1
```

The local fixture uses `Pin: release o=Lunara` instead because both archives
are read from `file:` and have no distinct hostnames. After configuring the
real source and preferences in a disposable VM, check both
`apt-cache policy lunara-lpkg` and `apt-cache policy bash`; the former must
come from Lunara, and native packages must stay with Ubuntu. Do not copy
the example URL, fixture keys, or empty packages to real systems.

## Rehearse key rotation and recover a staged archive

Run `make deb` and then `bash scripts/test-staged-apt-rotation.sh dist/lunara-lpkg.deb`.
The rehearsal uses an isolated APT cache and a disposable `file:` source.
It generates two test signers and a second package revision. Neither
package is installed, and the host's APT configuration remains untouched.

1. With the old signer still serving the archive, give clients an overlap
   keyring scoped to that source through `Signed-By`. Verify they can
   still read the old archive.
2. Switch the archive to the new signer and verify the exact package bytes.
   Clients that received only the old key must refuse the new signature.
3. After the rollout is confirmed, retire the old key from the scoped
   client keyring. Verify that an old-signed archive is rejected.
4. A valid signature does not excuse expired Release metadata. Preserve
   APT date and expiry checks. Before `Valid-Until`, stage fresh metadata
   signed with the current key. Never reuse expired metadata by relaxing APT.
5. If package contents fail their signed hash check, restore the last
   verified complete snapshot at the same or newer package version,
   keeping the current signer and valid metadata. The test restores the
   intact snapshot, then rechecks the candidate and compares the downloaded
   bytes with the original package.

The local atomic symlink switch models a snapshot change; it is **not**
a publishing command or a hosted-server/CDN test. Real clients need a
trusted channel to receive the new scoped public key ahead of the switch.
Keep signing material offline and retain previous immutable pool objects
for in-flight clients without re-enabling a retired key or serving stale
metadata.
