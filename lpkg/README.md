# lpkg 0.1 — modular foundation

A normal Ubuntu/dpkg system with two independent engines. This first version delegates actual resolution and package transactions to Ubuntu APT's apt-get executable (which uses libapt-pkg). It does not implement a new DEB format, a custom resolver or a direct C++ libapt-pkg binding.

- `lpkg install git`, `lpkg remove git`, `lpkg update`, `lpkg upgrade`, `lpkg search git`, `lpkg info git`, `lpkg list`
- `lpkg module list`, `lpkg module info development`, `lpkg module plan development`, `sudo lpkg module install development`, `lpkg module status`, `sudo lpkg module remove development`
- `lpkg profile list`, `lpkg profile show ready-to-use`, `sudo lpkg profile install build-my-system`

On a fresh image run `sudo lpkg update` before installing new packages. Plan uses APT simulation; installation uses APT's native prompts and refuses transactions requiring removals. A package module is registered only after its packages are installed. Module removal unregisters it **without removing any DEBs**; it is not a feature-disable operation. This intentionally preserves individually installed and shared packages. APT marks requested packages manual, and safe ownership-aware cleanup is future work. Ordinary apt/dpkg remain usable; module status detects missing direct packages. This is not transactional rollback: APT can partially change packages on failure, and external APT operations are outside the lpkg lock.

## Registry

The installed root-owned registry is /usr/share/lunara/modules/registry.json; state is /var/lib/lpkg/modules.json. Built-in official modules are bootstrapped from the existing ISO package lists. The registry also supports independent GitHub repositories with a root-level module.json, reviewed commit SHA and SHA-256 digest. The following illustrates a registry entry (replace the example placeholders with real reviewed values):

```json
{
  "channel": "community",
  "protected": false,
  "repository": "example/my-module",
  "commit": "40-lowercase-hex-characters",
  "sha256": "64-lowercase-hex-characters"
}
```

The registry is currently bundled, not automatically fetched or cryptographically signed separately. An external signed registry and community submission workflow are next steps. Remote manifests are bounded, pinned, strictly parsed and never executed. No module-supplied scripts, DEB URLs, repositories, options or root filesystem overlays are accepted. Packages come from the administrator's configured APT sources, including any third-party sources already configured; APT's trust policy applies. A valid package may still contain privileged maintainer scripts. Module metadata is not a sandbox.

## Local trusted system extensions (experimental)

Magisk-inspired local extensions are implemented for systemd drop-ins only. They are separate from DEB packages and the remote package-module registry. Import requires explicit root trust and stores the reviewed JSON disabled. The example changes only NetworkManager's process priority.

```sh
sudo lpkg extension import /usr/share/lunara/modules/examples/network-priority.json --trust-root
sudo lpkg extension enable network-priority-demo
sudo systemctl daemon-reload
lpkg extension list
sudo lpkg extension disable network-priority-demo
sudo systemctl daemon-reload
sudo lpkg extension remove network-priority-demo
```

A systemd generator materializes enabled drop-ins under the runtime generator directory at boot and daemon-reload. It does not replace DEB-owned files. Changes are staged until reload or reboot; already-running services are not automatically restarted. The safe-mode GRUB entry passes `lunara.modules=off` and suppresses generation for that boot. This is not a security sandbox or a rollback mechanism: trusted drop-ins can execute root commands and their effects may persist. Never import an unreviewed extension. Two enabled extensions targeting the same unit are rejected. The engine is intentionally not an arbitrary overlay or script runner. See [systemd.generator(7)](https://www.freedesktop.org/software/systemd/man/latest/systemd.generator.html).

## Roadmap

Future extension types can add managed assets, configuration and narrow mount mechanisms with explicit ownership and recovery. Do not mount an overlay over all of /usr or /etc while dpkg is writing. Remote privileged extensions, arbitrary overlays, and automatic rollback are not implemented. Installer UX will offer Ready to use and Let me build my system; the profiles in this release are CLI metadata, not an installer. Ready-to-use currently corresponds to the existing desktop preview, not a complete consumer application bundle.
