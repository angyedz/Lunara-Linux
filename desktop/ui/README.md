# Lunara UI · foundation

A small, reusable Qt 6 QML module for future Lunara applications. The initial API is experimental.

```qml
import QtQuick
import QtQuick.Controls
import Lunara.UI as L

L.AppWindow {
    visible: true
    width: 640
    height: 480
    L.Card {
        anchors.centerIn: parent
        Button { text: qsTr("Example") }
    }
}
```

The module provides palette and spacing tokens, a native application window, a card, a section heading and a composable settings row. Standard Qt Quick Controls remain responsible for buttons, keyboard input, switches, dialogs and accessibility. ActionButton, NavigationItem, Toggle, ValueSlider and InputField specialize the native controls' visual delegates, preserving Qt input and accessibility behavior. Unstyled controls use Fusion in the gallery. The module itself does not impose an application-wide style. Theme overrides are local to the current QML engine; they are not system configuration.

## Build and test on Ubuntu 26.04

```sh
sudo apt install build-essential cmake ninja-build qt6-base-dev qt6-declarative-dev \
    qt6-qpa-plugins qml6-module-qtquick qml6-module-qtquick-controls \
    qml6-module-qtquick-layouts qml6-module-qtquick-window \
    qml6-module-qtquick-templates qml6-module-qtqml-workerscript \
    qml6-module-qtqml qml6-module-qttest xvfb xauth
cmake -S desktop/ui -B build/ui -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build/ui
QT_QPA_PLATFORM=xcb QT_QUICK_BACKEND=software xvfb-run -a ctest --test-dir build/ui --output-on-failure
build/ui/lunara-ui-gallery --theme dark
```

To install the QML module into the normal distro import path, configure with `-DCMAKE_INSTALL_PREFIX=/usr` and stage the installation with `DESTDIR` for packaging. No system files need to be installed to use the self-contained gallery or tests.

## Upstream references and boundaries

- [LingmoUI](https://github.com/LingmoOS/LingmoUI): reference for a shared Qt Quick control library, style and gallery structure. GPLv3; no Lingmo code, assets, fonts or runtime dependency are included.
- [Qt control customization](https://doc.qt.io/qt-6.10/qtquickcontrols-customize.html): specialize visual delegates without replacing native input logic.
- [Qt Quick Controls Fusion](https://doc.qt.io/qt-6/qtquickcontrols-fusion.html): use the standard palette-aware controls rather than reimplementing interaction.
- [Qt QML modules](https://doc.qt.io/qt-6/qtqml-modules-qmldir.html): standard declarative module registration.
- [Qt Quick Test](https://doc.qt.io/qt-6/qtquicktest-index.html): real QML interaction tests.
- [KDE Kirigami](https://develop.kde.org/frameworks/kirigami/): candidate for future navigation and application layouts; no dependency added until needed.

Native X11 windows are intentionally retained. Custom window decorations, KDE color scheme synchronization, production application navigation, Debian packaging, hardware rendering and release licensing are not yet completed. Xvfb tests the Qt XCB platform, not the full Plasma/KWin session.


### Glass surfaces

The shared `Card` component exposes an opt-in `glass` variant. It uses restrained translucent tints and a quiet top-edge highlight; opaque defaults remain unchanged for applications that do not opt in. Theme.qml provides sidebar, field, selected and hover tokens so applications share the same visual language. The effect deliberately does not require compositor blur, keeping the UI readable in X11 sessions and software-rendered previews.
