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

### Matte interface refresh

Settings uses the shared low-chroma Lunara palette, compact native navigation with a pinned About entry, and responsive hardware tiles using real backend values. Both themes remain readable without compositor blur. No Windows assets or new system operations are included.

The floating layout adds a separate inset navigation surface, shared typography tokens, and lightweight two-layer elevation on glass cards. The system font family is retained; no proprietary fonts, blur shaders or compositor effects are required. Hardware and theme cards adapt to the available content width.
