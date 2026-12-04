import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Control {
    id: root
    property string title
    property string description
    property Component accessory
    readonly property Item accessoryItem: accessoryLoader.item

    padding: 0
    implicitWidth: implicitContentWidth + leftPadding + rightPadding
    implicitHeight: Math.max(54, implicitContentHeight + topPadding + bottomPadding)

    // Composition only: the native accessory retains its own focus, input and
    // accessibility semantics. The row does not pretend to be a button.
    contentItem: RowLayout {
        spacing: Theme.largeSpacing

        ColumnLayout {
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            spacing: 4
            Label {
                Layout.fillWidth: true
                text: root.title
                color: Theme.text
                font.pixelSize: Theme.bodySize
                font.weight: Font.Medium
                wrapMode: Text.WordWrap
            }
            Label {
                Layout.fillWidth: true
                visible: root.description.length > 0
                text: root.description
                color: Theme.secondaryText
                font.pixelSize: Theme.captionSize
                wrapMode: Text.WordWrap
            }
        }
        Loader {
            id: accessoryLoader
            Layout.alignment: Qt.AlignVCenter
            sourceComponent: root.accessory
        }
    }
}
