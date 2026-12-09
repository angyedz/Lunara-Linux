# Testing signed lpkg updates

Run `bash scripts/test-lpkg-apt.sh` from the checkout. The default runner is
Docker with `ubuntu:26.04`; a working container engine and Internet access
to fetch the image and Ubuntu build dependencies are required. Set
`CONTAINER_ENGINE=podman` to use Podman, or
`LUNARA_APT_TEST_IMAGE` to override the Ubuntu image.

The disposable container builds two Debian revisions of `lunara-lpkg` and
serves them from a temporary APT archive over loopback HTTPS. APT verifies
the server identity and certificate using a temporary CA scoped to the
loopback host. It checks the archive signature separately, using a
source-specific `signed-by=` keyring.

The test installs version one normally, rejects metadata signed by an
untrusted key, then signs the same metadata with the trusted key and
verifies that a wrong CA still prevents the HTTPS connection. With both
trust checks passing, APT upgrades to version two. The test checks dpkg
ownership and version plus a persistent state marker. This checks package
distribution; it does not replace the real systemd lifecycle and module-data
test in CI.

The test does **not** create a production key, publish a feed, add a source
to the ISO, or verify a public HTTPS deployment. Ubuntu remains the source for native
system packages, and `.lmod` updates remain separate. For a production APT
feed, scope the public key to the Lunara source, keep the signing key out of
Git, and publish signed metadata with the corresponding package files only
after CI has validated them.
