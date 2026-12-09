# Signed OTA for Lunara extensions

There is no default publisher or automatic task enabled on the ISO. Configure
an operator-controlled HTTPS origin and distribute its Ed25519 public key out
of band. Never put the private key in Git, on an ISO, or on the public server.

## Publisher

Build a reviewed module bundle and stage a signed snapshot locally:

```sh
umask 077
openssl genpkey -algorithm ED25519 -out publisher-private.pem
openssl pkey -in publisher-private.pem -pubout -out publisher.pem
python3 lpkg/build-module.py lpkg/examples/runtime-demo /tmp/runtime-demo.lmod
python3 lpkg/publish-ota.py --key publisher-private.pem --output ota-snapshot /tmp/runtime-demo.lmod
```

Upload `index.json`, `index.sig` and the content-addressed `bundles/` directory.
Publish bundles first, then switch the index and signature together where
possible. Serve those exact paths directly (no redirects). Refresh the signed
catalog before it expires. Stage fresh bundles and increment their Debian-order
version for each update. Private and public signing keys are not staged.

## Client

Install reviewed modules locally as usual. Put the HTTPS base URL in
`/etc/lunara/module-ota/origin`, the pinned public key in `publisher.pem` in
that same directory, and the explicitly enrolled module IDs (one per line) in
`allowed-modules`. Make all three files and their directory root-owned and not
writable by other users. Only enroll modules for which that publisher is trusted
to supply executable updates. Re-enroll only after checking a publisher's key.

```sh
lpkg module ota check
sudo lpkg module stop runtime-demo
sudo lpkg module disable runtime-demo
sudo lpkg module ota apply runtime-demo
sudo lpkg module start runtime-demo
```

The client verifies the signature, expiration, exact archive length and SHA-256,
module identity, policy, version increment, DEB requirements, and quiescence. It
does not fetch unsigned bundles or upgrade native/root modules. The update
retains a previous version; stop and disable the module and its dependents
before running `sudo lpkg module rollback runtime-demo`.

Optional: enable the daily timer with
`sudo systemctl enable --now lunara-module-ota.timer`. It only upgrades enrolled,
stopped and disabled modules and does not stop or start services. It skips an
automatic retry after rollback; a manual OTA can retry. Live restart, health
checks and multi-module atomic transactions are not included. Recovery mode
(`lunara.modules=off`) suppresses OTA application and Settings cards.


## Testing the HTTPS update path

The `lmr-https` CI job installs the real `lunara-lpkg` package on a disposable
systemd runner and serves a signed fixture on loopback HTTPS. It uses a short-
lived CA trusted only by the test service, checks enrollment and running-module
deferral, then checks signature rejection, upgrade, rollback and data retention.
No public OTA source or production signing key is needed. The test deliberately
refuses to proceed over existing OTA configuration or demo state.
