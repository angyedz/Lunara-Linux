# Lunara Settings

A small native Qt/QML application built on Lunara UI. Appearance, Devices and Connections open installed KDE Configuration Modules (KCMs) through the upstream `kcmshell6` launcher. Availability is discovered asynchronously. Missing modules are disabled and identified; the About page reports actual OS, kernel and CPU architecture via Qt.

This first version deliberately opens upstream dialogs separately. No fake configuration values, privileged operations or alternative KDE configuration backend. Future integration should retain those backends and improve navigation only where useful.

Build with Qt 6 development packages and installed KDE modules:

```sh
cmake -S desktop/settings -B build/settings -G Ninja
cmake --build build/settings
build/settings/lunara-settings
```

See [product principles](../../docs/product-principles.md). The CI installs actual KDE modules, tests discovery, and captures the running Settings application under X11. The tests do not alter host preferences.
