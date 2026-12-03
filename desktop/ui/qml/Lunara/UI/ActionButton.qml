import QtQuick
import QtQuick.Controls as C

C.Button {
    id: control
    // Qt supplies the accessible button, keyboard shortcuts, icons and click handling.
    property bool primary: false
    horizontalPadding: 16
    verticalPadding: 9
    hoverEnabled: true
    palette.buttonText: primary && enabled ? Theme.onAccent : Theme.text

    background: Rectangle {
        implicitWidth: 100
        implicitHeight: 36
        radius: 7
        color: {
            const base = control.primary || control.checked ? Theme.accent : Theme.field
            if (!control.enabled)
                return Theme.field
            if (control.down)
                return Qt.darker(base, 1.16)
            if (control.hovered)
                return Theme.dark ? Qt.lighter(base, 1.12) : Qt.darker(base, 1.06)
            return base
        }
        border.width: control.visualFocus ? 2 : 1
        border.color: control.visualFocus ? Theme.text
                      : control.primary && control.enabled ? Theme.accent : Theme.border
    }
}
