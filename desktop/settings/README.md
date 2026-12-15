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

The refreshed application has grouped icon navigation, search, direct system color-scheme selection and a native About page using actual Linux/Qt hardware and OS information. Other advanced sections launch the discovered KDE modules; they are not yet embedded. The system filesystem figure is not total physical disk capacity. CI captures dark appearance, dark About and light About without changing host settings.

### Penumbra interface

The compact sidebar keeps the selected section visible and pins About below the
category list. Use Ctrl+F (the platform Find shortcut) to focus search, Enter to
open its first matching category, or Escape to clear it. Tab moves between
navigation and real controls. A focused control scrolls into view when needed.

Appearance starts with three compact representations of the actual palette
choices. The indicator reflects the current KDE color scheme, and an unavailable
scheme cannot be selected. Advanced controls retain native KDE launchers, now
activated from the full row. About uses responsive tiles populated by the real
backend. Both themes use the shared Lunara UI palette; no custom window
decorations, proprietary assets, blur or compositor effects are required.
