import QtQuick
import QtQuick.Controls as C

C.TextField {
    id: control
    padding: 10
    color: Theme.text
    placeholderTextColor: Theme.secondaryText
    selectByMouse: true
    background: Rectangle {
        implicitWidth: 160
        implicitHeight: 38
        radius: 7
        color: Theme.field
        border.width: control.activeFocus ? 2 : 1
        border.color: control.activeFocus ? Theme.accent : Theme.border
        opacity: control.enabled ? 1 : 0.5
    }
}
