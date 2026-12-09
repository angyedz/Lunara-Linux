# Testing signed lpkg updates

Run `bash scripts/test-lpkg-apt.sh` from the checkout. The default runner is
Docker with `ubuntu:26.04`; a working container engine and Internet access
to fetch the image and Ubuntu build dependencies are required. Set
`CONTAINER_ENGINE=podman` to use Podman, or
`LUNARA_APT_TEST_IMAGE` to override the Ubuntu image.

The disposable container builds two Debian revisions of `lunara-lpkg` and
serves them from a temporary flat `file:` APT archive. The test uses APT's
normal `InRelease` signature verification and a source-specific
`signed-by=` keyring. It installs version one normally, rejects metadata
signed by a second, untrusted key, then signs the same metadata with the
trusted key and upgrades to version two. It checks dpkg ownership and
version plus a persistent state marker. This checks package distribution;
it does not replace the real systemd lifecycle and module-data test in CI.

The test does **not** create a production key, publish a feed, add a source
to the ISO, or verify HTTPS deployment. Ubuntu remains the source for native
system packages, and `.lmod` updates remain separate. For a production APT
feed, scope the public key to the Lunara source, keep the signing key out of
Git, and publish signed metadata with the corresponding package files only
after CI has validated them.
