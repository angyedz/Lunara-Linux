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

## Roadmap

A separate privileged system-extension engine is planned for Magisk-like behavior: managed file ownership, explicit activation/deactivation, conflict checks, opt-in root trust, boot-safe recovery, and a narrow mount or configuration strategy compatible with APT. Do not mount an overlay over all of /usr or /etc while dpkg is writing. The v0.1 CLI intentionally has no enable/disable command or arbitrary extension hooks. Installer UX will offer Ready to use and Let me build my system; the profiles in this release are CLI metadata, not an installer. Ready-to-use currently corresponds to the existing desktop preview, not a complete consumer application bundle.
