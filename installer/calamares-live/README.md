# Lunara's Calamares live preview

This is branding and configuration for the distribution's **real Calamares
binary**, not an alternate installer. The packaged native welcome module
provides the application locale chooser. The welcome text attributes Calamares;
Lunara supplies its own Penumbra stylesheet, emblem and eclipse artwork. No
upstream source, settings, or artwork was copied into this profile.

The only step is `show: [welcome]`. There is no `exec` phase, target selection,
partition probe, network/GeoIP check, log uploader, or Install action. The live
profile is separate from the guarded developer pre-write fixture; do not merge
their module lists or reuse the pre-write profile on live media. It can write
ordinary application-session logs, never target/installation data.

A distribution integration should install this configuration root-owned, link
its `qml` to the packaged `/usr/share/calamares/qml`, and launch
`calamares --config <installed-config-directory>` as the ordinary live user,
with no privilege wrapper and no fallback to another profile. Close the preview
with the window manager. The language chooser changes Calamares' interface, not
the running system language.

CI exercises the Ubuntu Resolute package in a diskless, offline, read-only
container as an unprivileged user. The screenshot is taken from the mapped
application window, not a reconstruction. A mapped window is evidence only for
this preview, not for successful installation or booting an installed system.

Upstream references:
[Calamares 3.3.14 branding](https://github.com/calamares/calamares/blob/v3.3.14/src/branding/default/branding.desc),
[welcome requirements](https://github.com/calamares/calamares/blob/v3.3.14/src/modules/welcome/welcome.conf).
