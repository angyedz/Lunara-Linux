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

    readonly property color window: dark ? "#171b27" : "#f3f5f8"
    readonly property color surface: dark ? "#222838" : "#ffffff"
    readonly property color field: dark ? "#1c2231" : "#f7f8fa"
    readonly property color border: dark ? "#343e54" : "#dce1e8"
    readonly property color text: dark ? "#eef2ff" : "#19212d"
    readonly property color secondaryText: dark ? "#aebad0" : "#4d5a6d"
    readonly property color accent: dark ? "#adbaff" : "#245fa7"
    readonly property color onAccent: dark ? "#191f35" : "#ffffff"

    // Restrained glass surfaces: translucent tints and quiet edge highlights.
    // They remain legible even when the desktop compositor is unavailable.
    readonly property color sidebar: dark
        ? Qt.rgba(0.102, 0.125, 0.184, 0.98)
        : Qt.rgba(0.99, 0.99, 1.0, 0.96)
    readonly property color glassSurface: dark
        ? Qt.rgba(0.133, 0.157, 0.220, 0.99)
        : Qt.rgba(1.0, 1.0, 1.0, 0.94)
    readonly property color glassField: dark
        ? Qt.rgba(0.071, 0.094, 0.149, 0.86)
        : Qt.rgba(1.0, 1.0, 1.0, 0.9)
    readonly property color glassBorder: dark ? "#38445e" : "#dfe4eb"
    readonly property color glassHighlight: dark
        ? Qt.rgba(1.0, 1.0, 1.0, 0.055)
        : Qt.rgba(1.0, 1.0, 1.0, 0.65)
    readonly property color hoverSurface: dark ? "#293246" : "#e8edf4"
    readonly property color selectedSurface: dark ? "#303b58" : "#e2eaf5"
    readonly property color selectedBorder: dark ? "#4b5c82" : "#d1dce9"
    readonly property color iconSurface: dark ? "#303b51" : "#536b86"
    readonly property color iconSelected: dark ? "#465578" : "#42658c"

    // Shared type scale; retain the platform font family and native text rendering.
    readonly property int captionSize: 12
    readonly property int bodySize: 14
    readonly property int subtitleSize: 16
    readonly property int sectionSize: 17
    readonly property int pageTitleSize: 29
    readonly property int displaySize: 34

    // Low-cost elevation, also supported by the software Qt Quick renderer.
    readonly property color shadowNear: dark ? Qt.rgba(0, 0, 0, 0.16) : Qt.rgba(0.16, 0.23, 0.33, 0.065)
    readonly property color shadowFar: dark ? Qt.rgba(0, 0, 0, 0.07) : Qt.rgba(0.16, 0.23, 0.33, 0.028)
    readonly property int smallSpacing: 8
    readonly property int spacing: 12
    readonly property int largeSpacing: 20
    readonly property int radius: 10
}
