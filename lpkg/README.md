# lpkg 0.6 — native packages and independent modules

Lunara is a conventional mutable Ubuntu system. APT/dpkg own Linux, KDE, audio,
networking, drivers and ordinary applications. LMR is an optional extension
platform, not a way to partition the operating system into package groups.

- `lpkg install git`, `lpkg remove git`, `lpkg update`, `lpkg upgrade`,
  `lpkg upgrade git`, `lpkg search git`, `lpkg info git`, `lpkg list`
- `lpkg module list`, `lpkg module install FILE.lmod --trust-code`,
  `lpkg module enable ID`, `lpkg module start ID`, `lpkg module rollback ID`
- `lpkg profile list`, `lpkg profile show development`,
  `sudo lpkg profile install development`

The package backend remains apt-get (using libapt-pkg internally) and dpkg.
Targeted upgrade uses --only-upgrade and requires the package to be installed.
APT owns dependency resolution and essential-package protections. Profiles are
plain optional package selections, not installed objects: no versions, lifecycle,
ownership or module state. The ISO installs its native package lists directly.
The old prototype package-module registry is retired. Existing /var/lib/lpkg/modules.json
and old registry files are ignored, not deleted or migrated; no packages or
runtime bundles are removed by this change. Existing .lmod bundles remain compatible.
The module command now invokes LMR; runtime and module runtime remain aliases.

Modules may require DEBs; those packages are not owned by the module. Native
APT operations do not rebuild or replace .lmod bundles. LMR checks presence and
optional declared version bounds, not ABI compatibility. Native APT remains
available independently; Ubuntu security updates do not depend on an LMR release.

## Terminal installs

In a terminal, `lpkg install` and `lpkg profile install` use short `::`
sections and APT's real package summary, confirmation and dpkg progress.
This also applies to an explicit local `.deb`. `-y` still delegates
confirmation policy to APT; no second prompt is added. `NO_COLOR` and
`TERM=dumb` disable color and fancy progress. Pipes and logs keep the
regular APT output, without decorative sections. No output mode changes
module compatibility, local archive verification or package ownership.

## Installing and updating lpkg itself

New ISO builds install `lunara-lpkg` through dpkg. Build a local package with
`make deb` and install or update it with
`sudo apt install ./dist/lunara-lpkg.deb` on a Lunara system. To verify ownership
and the Debian package version, use `dpkg-query -S /usr/bin/lpkg` and
`dpkg-query -W lunara-lpkg`. Already-running module services are not restarted
by this package. If systemd unit definitions change, reload them with
`sudo systemctl daemon-reload` before restarting a module yourself.

A package upgrade replaces program files, not installed modules, runtime data,
local enrollment, or systemd enablement links. The package does not configure
an APT repository; a signed Lunara repository is a separate release step. The
first install on an older image can take ownership of the formerly copied files.
See [the signed APT rehearsal](../docs/lpkg-apt.md) for the disposable test.

## Local trusted system extensions (experimental)

Magisk-inspired local extensions are implemented for systemd drop-ins only. They are separate from DEB packages and the runtime bundle engine. Import requires explicit root trust and stores the reviewed JSON disabled. The example changes only NetworkManager's process priority.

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

Download a module from its author yourself, then pass the local `.lmod` bundle to Lunara. There is no built-in discovery catalog, GitHub lookup, or install-by-URL. `lpkg module review FILE.lmod --json` is the read-only API for a frontend; `sudo lpkg module install FILE.lmod --trust-code` installs the reviewed file after explicit consent, disabled and stopped. Unlike package profiles they own files and a running service. Installed code lives under /var/lib/lunara/modules/ID/ (module.json, bin/, lib/, config/, assets/). A separate systemd StateDirectory /var/lib/lunara-runtime/ID stores persistent service data; with DynamicUser systemd may use /var/lib/private internally. DEB dependencies are installed separately via lpkg or apt; runtime checks their presence but never uninstalls them. No global mounts, copied DEB dependencies or host library injection.

```sh
python3 lpkg/build-module.py lpkg/examples/runtime-demo /tmp/runtime-demo.lmod
lpkg module review /tmp/runtime-demo.lmod
sudo lpkg module install /tmp/runtime-demo.lmod --trust-code
sudo lpkg module enable runtime-demo
sudo lpkg module start runtime-demo
lpkg module status runtime-demo
sudo lpkg module logs runtime-demo
sudo lpkg module disable runtime-demo
sudo lpkg module remove runtime-demo
```

The legacy lpkg runtime and lpkg module runtime aliases remain available. Enable configures normal boot; start launches now. Disable stops the service and removes its boot link. Removal requires the unit to be disabled and stopped, and retains data and DEBs. Bundles support optional requires and conflicts lists of runtime IDs. Install dependencies first. Conflicts prevent co-installation, including reverse declarations; dependency cycles are rejected. The engine installs a managed systemd drop-in for BindsTo and After, so starting a consumer starts its provider, and stopping a provider stops its active consumers. This is process activation ordering, not application readiness or an IPC protocol. A disabled provider can still start as a dependency. Disable enabled consumers before disabling their provider; removal refuses any installed dependent. One foreground service per bundle is supported.

To update a bundle, disable and stop it and its direct dependents first, then run `sudo lpkg module upgrade new.lmod --trust-code` (add --trust-root for native). The ID and mode and dependency/conflict sets must match the installed module, with a different version string. The code directory is atomically exchanged using Linux renameat2; unsupported filesystems fail without replacing it. The data directory and DEBs are not changed. The new service stays disabled/stopped until explicitly started. One previous code tree is retained in .previous-ID in the module store. Use `lpkg module history ID` to inspect the two versions and `sudo lpkg module rollback ID` to exchange them, while the module and direct dependents are disabled and stopped. Native and hybrid modes require their respective consent flags again. Removal deletes both code trees but leaves data. Rollback affects code only, not DEBs or data changes; the previous version may be incompatible with newer data. This is not a crash-durable multi-step transaction, automatic health-check rollback, semantic version comparison or data migration.

Isolated mode uses DynamicUser, read-only host filesystem, private network/device/tmp namespaces, no capabilities, and a private writable state directory. It does not provide a separate distro root, hide all readable host files, or guarantee protection from untrusted code; review every bundle. Native mode runs as root and requires --trust-root in addition to --trust-code. It can change the host permanently; safe mode does not undo damage. Hybrid mode currently supports one explicit network permission: set mode to hybrid and permissions to ["network"], then install with --trust-code --allow-network. The service remains non-root with the isolated template's other restrictions, but uses the host network namespace (including localhost, outbound traffic and listening sockets). This is not an egress-only policy. No D-Bus or arbitrary host write permissions are granted. Signed OTA and read-only Settings cards are described below. Further hybrid permissions and a GUI for privileged management are not implemented. All unit templates refuse startup with lunara.modules=off; normal DEB packages are unaffected.

## Roadmap

Future extension types can add managed assets, configuration and narrow mount mechanisms with explicit ownership and recovery. Do not mount an overlay over all of /usr or /etc while dpkg is writing. Remote privileged extensions, arbitrary overlays, and automatic rollback are not implemented. Installer UX will offer Ready to use and Let me build my system; the optional package selections in this release are CLI metadata, not an installer. Ready-to-use currently corresponds to the existing desktop preview, not a complete consumer application bundle.

## Platform integration (lpkg 0.6)

- Modules own their code and data, not DEBs. The manifest's `packages` list
  still names required native packages. Optionally add e.g.
  `"package_versions":{"python3":{"min":"3.10","before":"4"}}`.
  LMR checks installed versions on install, start, update and rollback using
  Debian version ordering. lpkg also checks APT's simulated install, remove or
  upgrade against installed modules. Bare APT and other frontends are not
  intercepted; if they change dependencies, LMR checks compatibility on the
  next launch. A concurrent bare APT invocation is outside lpkg's transaction.
- Installed modules may ship `config/settings.json` containing only
  `{"schema":1,"title":"…","description":"…"}`. Read it through
  `lpkg module settings-json` (schema 1); Lunara Settings shows it under
  **Lunara extensions**. These are plain-text cards, not arbitrary QML,
  commands or privileged controls. Modules without a card stay unchanged.
- See [OTA operations](../docs/module-ota.md) for signing, client enrollment,
  upgrades, and rollback. Updates are opt-in and separate from native APT.

### Install a local Debian package

Use `sudo lpkg install ./app.deb` (an absolute path or a path starting with
`../` also works). Use one file per command; APT resolves its dependencies
from the configured repositories. Named packages such as `sudo lpkg install
git` and `.lmod` imports via the module command remain separate.

Only install local DEBs you trust: their maintainer scripts run as root.
A standalone DEB is not authenticated by APT repository signatures.
`lpkg` first copies the regular file to a root-controlled staging directory
(final symlinks are refused; 4 GiB maximum). It then checks APT's simulated
plan against existing module package bounds, refuses removals, and checks
the actual archives APT offers to dpkg against the approved package versions
and the exact local bytes. A file already installed at the same version
is not automatically reinstalled.
