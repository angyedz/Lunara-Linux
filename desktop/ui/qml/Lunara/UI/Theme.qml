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

    readonly property color window: dark ? "#1b2028" : "#f1f3f6"
    readonly property color surface: dark ? "#252c36" : "#ffffff"
    readonly property color field: dark ? "#1f2630" : "#f7f8fa"
    readonly property color border: dark ? "#414b59" : "#d3d9e2"
    readonly property color text: dark ? "#edf2f8" : "#19212d"
    readonly property color secondaryText: dark ? "#b3bfce" : "#4d5a6d"
    readonly property color accent: dark ? "#8ab9fb" : "#2368bb"
    readonly property color onAccent: dark ? "#182435" : "#ffffff"

    // Restrained glass surfaces: translucent tints and quiet edge highlights.
    // They remain legible even when the desktop compositor is unavailable.
    readonly property color sidebar: dark
        ? Qt.rgba(0.13, 0.16, 0.20, 0.96)
        : Qt.rgba(1.0, 1.0, 1.0, 0.72)
    readonly property color glassSurface: dark
        ? Qt.rgba(0.16, 0.19, 0.23, 0.94)
        : Qt.rgba(1.0, 1.0, 1.0, 0.84)
    readonly property color glassField: dark
        ? Qt.rgba(0.10, 0.13, 0.17, 0.72)
        : Qt.rgba(1.0, 1.0, 1.0, 0.62)
    readonly property color glassBorder: dark ? "#465364" : "#d7dfe9"
    readonly property color glassHighlight: dark
        ? Qt.rgba(1.0, 1.0, 1.0, 0.065)
        : Qt.rgba(1.0, 1.0, 1.0, 0.82)
    readonly property color hoverSurface: dark ? "#2b3541" : "#eef2f7"
    readonly property color selectedSurface: dark ? "#304258" : "#e8f0fa"
    readonly property color selectedBorder: dark ? "#52677f" : "#cbd9ea"
    readonly property color iconSurface: dark ? "#34485e" : "#e5edf6"
    readonly property color iconSelected: dark ? "#3d5875" : "#d8e7f8"

    readonly property int smallSpacing: 8
    readonly property int spacing: 12
    readonly property int largeSpacing: 20
    readonly property int radius: 10
}
