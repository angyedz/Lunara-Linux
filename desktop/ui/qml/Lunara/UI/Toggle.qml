import QtQuick
import QtQuick.Controls as C

C.Switch {
    id: control
    hoverEnabled: true
    // Style the indicator only; keep Qt's native switch interaction and text.
    indicator: Rectangle {
        implicitWidth: 44
        implicitHeight: 24
        x: control.text.length === 0
           ? control.leftPadding + (control.availableWidth - width) / 2
           : control.mirrored ? control.width - control.rightPadding - width : control.leftPadding
        y: control.topPadding + (control.availableHeight - height) / 2
        radius: height / 2
        color: control.checked ? Theme.accent : Theme.field
        border.width: control.visualFocus ? 2 : 1
        border.color: control.visualFocus ? Theme.text
                      : control.checked ? Theme.accent : Theme.border
        opacity: control.enabled ? 1 : 0.5

        Rectangle {
            width: parent.height - 8
            height: width
            radius: width / 2
            x: 4 + control.visualPosition * (parent.width - width - 8)
            anchors.verticalCenter: parent.verticalCenter
            color: control.checked ? Theme.onAccent : Theme.secondaryText
        }
    }
}
