import QtQuick
import QtQuick.Controls as C

C.Slider {
    id: control
    padding: 6
    hoverEnabled: true

    // Both orientations and mirrored horizontal layouts use native Qt positions.
    background: Item {
        x: control.leftPadding
        y: control.topPadding
        width: control.availableWidth
        height: control.availableHeight
        implicitWidth: control.horizontal ? 160 : 26
        implicitHeight: control.horizontal ? 26 : 160
        Rectangle {
            id: track
            width: control.horizontal ? parent.width - control.handle.width : 5
            height: control.horizontal ? 5 : parent.height - control.handle.height
            anchors.centerIn: parent
            radius: 2.5
            color: Theme.border
            Rectangle {
                width: control.horizontal ? track.width * control.position : track.width
                height: control.horizontal ? track.height : track.height * control.position
                x: control.horizontal && control.mirrored ? track.width - width : 0
                y: control.horizontal ? 0 : track.height - height
                radius: 2.5
                color: Theme.accent
            }
        }
        opacity: control.enabled ? 1 : 0.5
    }

    handle: Rectangle {
        implicitWidth: 18
        implicitHeight: 18
        x: control.leftPadding + (control.horizontal
           ? control.visualPosition * (control.availableWidth - width)
           : (control.availableWidth - width) / 2)
        y: control.topPadding + (control.horizontal
           ? (control.availableHeight - height) / 2
           : control.visualPosition * (control.availableHeight - height))
        radius: width / 2
        color: control.pressed ? Theme.accent : Theme.text
        border.color: control.visualFocus ? Theme.accent : Theme.border
        border.width: control.visualFocus ? 3 : 1
        opacity: control.enabled ? 1 : 0.5
    }
}
