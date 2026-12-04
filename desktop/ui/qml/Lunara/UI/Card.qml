import QtQuick
import QtQuick.Controls

Pane {
    id: root
    property bool glass: false
    padding: Theme.largeSpacing
    background: Item {
        // Two restrained offset layers provide depth without shaders, blur
        // or a compositor. Non-glass cards retain a simple flat surface.
        Rectangle {
            anchors.fill: parent
            anchors.leftMargin: -1
            anchors.rightMargin: -1
            anchors.topMargin: 4
            anchors.bottomMargin: -5
            radius: Theme.radius + 2
            color: Theme.shadowFar
            visible: root.glass
        }
        Rectangle {
            anchors.fill: parent
            anchors.topMargin: 2
            anchors.bottomMargin: -2
            radius: Theme.radius + 1
            color: Theme.shadowNear
            visible: root.glass
        }
        Rectangle {
            anchors.fill: parent
            color: root.glass ? Theme.glassSurface : Theme.surface
            radius: Theme.radius
            border.width: 1
            border.color: root.glass ? Theme.glassBorder : Theme.border

            Rectangle {
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.leftMargin: Theme.radius
                anchors.rightMargin: Theme.radius
                anchors.topMargin: 1
                height: 1
                color: Theme.glassHighlight
                visible: root.glass
            }
        }
    }
}
