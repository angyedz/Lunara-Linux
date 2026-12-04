pragma Singleton
import QtQuick

QtObject {
    // An application-local override; system mode follows the platform palette.
    property string mode: "system"
    readonly property SystemPalette platformPalette: SystemPalette {
        colorGroup: SystemPalette.Active
    }
    readonly property bool dark: mode === "dark" || (mode !== "light" &&
        (0.2126 * platformPalette.window.r + 0.7152 * platformPalette.window.g +
         0.0722 * platformPalette.window.b) < 0.5)

    readonly property color window: dark ? "#20242c" : "#f3f5f8"
    readonly property color surface: dark ? "#2b313a" : "#ffffff"
    readonly property color field: dark ? "#252a33" : "#f7f8fa"
    readonly property color border: dark ? "#383f4a" : "#dce1e8"
    readonly property color text: dark ? "#edf2f8" : "#19212d"
    readonly property color secondaryText: dark ? "#b3bfce" : "#4d5a6d"
    readonly property color accent: dark ? "#91bcf5" : "#245fa7"
    readonly property color onAccent: dark ? "#182435" : "#ffffff"

    // Restrained glass surfaces: translucent tints and quiet edge highlights.
    // They remain legible even when the desktop compositor is unavailable.
    readonly property color sidebar: dark
        ? Qt.rgba(0.15, 0.17, 0.20, 0.98)
        : Qt.rgba(0.99, 0.99, 1.0, 0.96)
    readonly property color glassSurface: dark
        ? Qt.rgba(0.17, 0.19, 0.23, 0.99)
        : Qt.rgba(1.0, 1.0, 1.0, 0.94)
    readonly property color glassField: dark
        ? Qt.rgba(0.12, 0.14, 0.17, 0.80)
        : Qt.rgba(1.0, 1.0, 1.0, 0.9)
    readonly property color glassBorder: dark ? "#39434f" : "#dfe4eb"
    readonly property color glassHighlight: dark
        ? Qt.rgba(1.0, 1.0, 1.0, 0.055)
        : Qt.rgba(1.0, 1.0, 1.0, 0.65)
    readonly property color hoverSurface: dark ? "#2d343f" : "#e8edf4"
    readonly property color selectedSurface: dark ? "#303c4b" : "#e2eaf5"
    readonly property color selectedBorder: dark ? "#48596d" : "#d1dce9"
    readonly property color iconSurface: dark ? "#333f4d" : "#536b86"
    readonly property color iconSelected: dark ? "#40546a" : "#42658c"

    // Shared type scale; retain the platform font family and native text rendering.
    readonly property int captionSize: 12
    readonly property int bodySize: 14
    readonly property int subtitleSize: 16
    readonly property int sectionSize: 18
    readonly property int pageTitleSize: 30
    readonly property int displaySize: 34

    // Low-cost elevation, also supported by the software Qt Quick renderer.
    readonly property color shadowNear: dark ? Qt.rgba(0, 0, 0, 0.16) : Qt.rgba(0.16, 0.23, 0.33, 0.065)
    readonly property color shadowFar: dark ? Qt.rgba(0, 0, 0, 0.07) : Qt.rgba(0.16, 0.23, 0.33, 0.028)
    readonly property int smallSpacing: 8
    readonly property int spacing: 14
    readonly property int largeSpacing: 24
    readonly property int radius: 12
}
