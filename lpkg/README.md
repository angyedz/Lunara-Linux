# lpkg 0.4 — modular foundation and runtime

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

## Lunara Module Runtime (experimental)

Runtime modules are local reviewed ZIP bundles with the .lmod extension. Unlike package profiles they own files and a running service. Installed code lives under /var/lib/lunara/modules/ID/ (module.json, bin/, lib/, config/, assets/). A separate systemd StateDirectory /var/lib/lunara-runtime/ID stores persistent service data; with DynamicUser systemd may use /var/lib/private internally. DEB dependencies are installed separately via lpkg or apt; runtime checks their presence but never uninstalls them. No global mounts, copied DEB dependencies or host library injection.

```sh
python3 lpkg/build-module.py lpkg/examples/runtime-demo /tmp/runtime-demo.lmod
sudo lpkg runtime install /tmp/runtime-demo.lmod --trust-code
sudo lpkg runtime enable runtime-demo
sudo lpkg runtime start runtime-demo
lpkg runtime status runtime-demo
sudo lpkg runtime logs runtime-demo
sudo lpkg runtime disable runtime-demo
sudo lpkg runtime remove runtime-demo
```

The same commands are available through lpkg module runtime. Enable configures normal boot; start launches now. Disable stops the service and removes its boot link. Removal requires the unit to be disabled and stopped, and retains data and DEBs. Bundles support optional requires and conflicts lists of runtime IDs. Install dependencies first. Conflicts prevent co-installation, including reverse declarations; dependency cycles are rejected. The engine installs a managed systemd drop-in for BindsTo and After, so starting a consumer starts its provider, and stopping a provider stops its active consumers. This is process activation ordering, not application readiness or an IPC protocol. A disabled provider can still start as a dependency. Disable enabled consumers before disabling their provider; removal refuses any installed dependent. One foreground service per bundle is supported.

To update a bundle, disable and stop it and its direct dependents first, then run `sudo lpkg runtime upgrade new.lmod --trust-code` (add --trust-root for native). The ID and mode and dependency/conflict sets must match the installed module, with a different version string. The code directory is atomically exchanged using Linux renameat2; unsupported filesystems fail without replacing it. The data directory and DEBs are not changed. The new service stays disabled/stopped until explicitly started. One previous code tree is retained in .previous-ID in the module store. Use `lpkg runtime history ID` to inspect the two versions and `sudo lpkg runtime rollback ID` to exchange them, while the module and direct dependents are disabled and stopped. Native and hybrid modes require their respective consent flags again. Removal deletes both code trees but leaves data. Rollback affects code only, not DEBs or data changes; the previous version may be incompatible with newer data. This is not a crash-durable multi-step transaction, automatic health-check rollback, semantic version comparison or data migration.

Isolated mode uses DynamicUser, read-only host filesystem, private network/device/tmp namespaces, no capabilities, and a private writable state directory. It does not provide a separate distro root, hide all readable host files, or guarantee protection from untrusted code; review every bundle. Native mode runs as root and requires --trust-root in addition to --trust-code. It can change the host permanently; safe mode does not undo damage. Hybrid mode currently supports one explicit network permission: set mode to hybrid and permissions to ["network"], then install with --trust-code --allow-network. The service remains non-root with the isolated template's other restrictions, but uses the host network namespace (including localhost, outbound traffic and listening sockets). This is not an egress-only policy. No D-Bus or arbitrary host write permissions are granted. Remote bundle downloads/signatures, automatic updates, further hybrid permission types, desktop integration and a GUI are not implemented. All unit templates refuse startup with lunara.modules=off; normal DEB packages and registered package profiles are unaffected.

## Roadmap

Future extension types can add managed assets, configuration and narrow mount mechanisms with explicit ownership and recovery. Do not mount an overlay over all of /usr or /etc while dpkg is writing. Remote privileged extensions, arbitrary overlays, and automatic rollback are not implemented. Installer UX will offer Ready to use and Let me build my system; the profiles in this release are CLI metadata, not an installer. Ready-to-use currently corresponds to the existing desktop preview, not a complete consumer application bundle.
