import QtQuick
import QtQuick.Controls as C

C.ItemDelegate {
    id: control
    horizontalPadding: 12
    verticalPadding: 10
    hoverEnabled: true
    palette.text: Theme.text
    palette.highlightedText: Theme.onAccent

    background: Rectangle {
        implicitHeight: 42
        radius: 7
        color: control.highlighted ? Theme.accent
              : control.down ? Theme.field
              : control.hovered ? Theme.field : "transparent"
        border.width: control.visualFocus ? 2 : 0
        border.color: control.highlighted ? Theme.onAccent : Theme.accent
        opacity: control.enabled ? 1 : 0.5
    }
}
