import QtQuick
import QtQuick.Controls

Pane {
    id: root
    property bool glass: false
    padding: Theme.largeSpacing
    background: Rectangle {
        color: root.glass ? Theme.glassSurface : Theme.surface
        radius: Theme.radius + (root.glass ? 2 : 0)
        border.width: 1
        border.color: root.glass ? Theme.glassBorder : Theme.border

        // A single, low-contrast edge highlight gives the surface a soft finish
        // without neon outlines, heavy shadows or a simulated sci-fi glow.
        Rectangle {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: 1
            height: 1
            radius: 1
            color: Theme.glassHighlight
            opacity: root.glass ? 1 : 0
        }
        Rectangle {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            anchors.margins: 1
            height: 1
            radius: 1
            color: Theme.dark ? Qt.rgba(0, 0, 0, 0.14) : Qt.rgba(0.20, 0.28, 0.38, 0.045)
            opacity: root.glass ? 1 : 0
        }
    }
}
