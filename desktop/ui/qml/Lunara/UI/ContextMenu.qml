import QtQuick
import QtQuick.Controls as C

C.Menu {
    id: control
    padding: 5
    margins: 8

    background: Rectangle {
        implicitWidth: 196
        radius: Theme.radius
        color: Theme.surface
        border.color: Theme.glassBorder
    }

    delegate: C.MenuItem {
        id: entry
        implicitHeight: 34
        hoverEnabled: true
        leftPadding: 10
        rightPadding: 10
        contentItem: Text {
            text: entry.text
            textFormat: Text.PlainText
            elide: Text.ElideRight
            verticalAlignment: Text.AlignVCenter
            color: entry.enabled ? Theme.text : Theme.secondaryText
            font.pixelSize: Theme.bodySize
            opacity: entry.enabled ? 1 : .65
        }
        background: Rectangle {
            radius: 6
            color: entry.highlighted ? Theme.selectedSurface :
                   entry.hovered ? Theme.hoverSurface : "transparent"
            border.width: entry.visualFocus ? 1 : 0
            border.color: Theme.accent
        }
    }
}
