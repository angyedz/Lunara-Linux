import QtQuick
import QtQuick.Controls as C

C.TextField {
    id: control
    padding: 10
    leftPadding: 12
    color: Theme.text
    placeholderTextColor: Theme.secondaryText
    selectByMouse: true
    background: Rectangle {
        implicitWidth: 160
        implicitHeight: 38
        radius: 9
        color: Theme.glassField
        border.width: control.activeFocus ? 2 : 1
        border.color: control.activeFocus ? Theme.accent : Theme.glassBorder
        opacity: control.enabled ? 1 : 0.5
        Rectangle {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: 1
            height: 1
            radius: 1
            color: Theme.glassHighlight
        }
    }
}
