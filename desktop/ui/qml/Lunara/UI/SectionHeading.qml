import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: root
    property string title
    property string description
    spacing: 5

    Label {
        Layout.fillWidth: true
        text: root.title
        color: Theme.text
        font.pixelSize: Theme.pageTitleSize
        font.weight: Font.DemiBold
        wrapMode: Text.WordWrap
    }
    Label {
        Layout.fillWidth: true
        visible: root.description.length > 0
        text: root.description
        color: Theme.secondaryText
        font.pixelSize: Theme.bodySize
        wrapMode: Text.WordWrap
    }
}
