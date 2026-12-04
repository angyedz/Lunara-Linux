import QtQuick
import QtQuick.Controls

ApplicationWindow {
    // Native window decorations, resizing and focus remain the window manager's job.
    font.pixelSize: Theme.bodySize
    color: Theme.window
    palette.window: Theme.window
    palette.windowText: Theme.text
    palette.base: Theme.field
    palette.alternateBase: Theme.surface
    palette.text: Theme.text
    palette.button: Theme.surface
    palette.buttonText: Theme.text
    palette.highlight: Theme.accent
    palette.highlightedText: Theme.onAccent
    palette.placeholderText: Theme.secondaryText
    palette.link: Theme.accent
    palette.mid: Theme.border
}
