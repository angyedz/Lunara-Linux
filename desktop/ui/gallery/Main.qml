import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Lunara.UI as L

L.AppWindow {
    id: window
    property string initialTheme: "system"
    visible: true
    width: 900
    height: 680
    minimumWidth: 760
    minimumHeight: 540
    title: qsTr("Lunara UI Gallery")
    Component.onCompleted: L.Theme.mode = initialTheme

    RowLayout {
        anchors.fill: parent
        spacing: 0

        Rectangle {
            Layout.fillHeight: true
            Layout.preferredWidth: 224
            color: L.Theme.surface
            ColumnLayout {
                anchors.fill: parent
                anchors.margins: L.Theme.largeSpacing
                spacing: L.Theme.spacing
                Label {
                    text: "Lunara UI"
                    color: L.Theme.text
                    font.pixelSize: 24
                    font.weight: Font.DemiBold
                }
                Label {
                    text: qsTr("Component gallery")
                    color: L.Theme.secondaryText
                }
                Item { Layout.preferredHeight: 12 }
                L.NavigationItem {
                    Layout.fillWidth: true
                    text: qsTr("Controls")
                    highlighted: pages.currentIndex === 0
                    onClicked: pages.currentIndex = 0
                }
                L.NavigationItem {
                    Layout.fillWidth: true
                    text: qsTr("Appearance")
                    highlighted: pages.currentIndex === 1
                    onClicked: pages.currentIndex = 1
                }
                Item { Layout.fillHeight: true }
                Label {
                    Layout.fillWidth: true
                    text: qsTr("Development preview · Qt Quick")
                    wrapMode: Text.WordWrap
                    color: L.Theme.secondaryText
                }
            }
        }

        StackLayout {
            id: pages
            Layout.fillWidth: true
            Layout.fillHeight: true

            ScrollView {
                id: controlsScroll
                clip: true
                contentWidth: availableWidth
                ColumnLayout {
                    width: controlsScroll.availableWidth - 2 * L.Theme.largeSpacing
                    x: L.Theme.largeSpacing
                    y: L.Theme.largeSpacing
                    spacing: L.Theme.largeSpacing
                    L.SectionHeading {
                        Layout.fillWidth: true
                        title: qsTr("Controls")
                        description: qsTr("Native Qt controls with Lunara styling.")
                    }
                    L.Card {
                        Layout.fillWidth: true
                        ColumnLayout {
                            width: parent.width
                            spacing: L.Theme.spacing
                            L.SettingRow {
                                Layout.fillWidth: true
                                title: qsTr("Example switch")
                                description: qsTr("Changes local preview state only.")
                                accessory: L.Toggle {
                                    id: exampleSwitch
                                    checked: true
                                    Accessible.name: qsTr("Example switch")
                                }
                            }
                            L.SettingRow {
                                Layout.fillWidth: true
                                title: qsTr("Example value")
                                description: qsTr("Use the arrow keys or drag the slider.")
                                accessory: L.ValueSlider {
                                    from: 0
                                    to: 100
                                    value: 65
                                    stepSize: 1
                                    width: 160
                                    Accessible.name: qsTr("Example value")
                                }
                            }
                            CheckBox {
                                text: qsTr("Example checkbox")
                                checked: true
                            }
                            L.InputField {
                                Layout.fillWidth: true
                                placeholderText: qsTr("Type something…")
                                Accessible.name: qsTr("Example text input")
                            }
                            L.ActionButton {
                                primary: true
                                text: qsTr("Open example dialog")
                                onClicked: exampleDialog.open()
                            }
                        }
                    }
                    Label {
                        Layout.fillWidth: true
                        text: qsTr("These controls demonstrate UI behavior, not system settings.")
                        color: L.Theme.secondaryText
                        wrapMode: Text.WordWrap
                    }
                    Item { Layout.preferredHeight: L.Theme.largeSpacing }
                }
            }

            ScrollView {
                id: appearanceScroll
                clip: true
                contentWidth: availableWidth
                ColumnLayout {
                    width: appearanceScroll.availableWidth - 2 * L.Theme.largeSpacing
                    x: L.Theme.largeSpacing
                    y: L.Theme.largeSpacing
                    spacing: L.Theme.largeSpacing
                    L.SectionHeading {
                        Layout.fillWidth: true
                        title: qsTr("Appearance")
                        description: qsTr("Preview the shared light and dark palettes.")
                    }
                    L.Card {
                        Layout.fillWidth: true
                        ColumnLayout {
                            width: parent.width
                            spacing: L.Theme.spacing
                            ButtonGroup { id: themes }
                            RadioButton {
                                ButtonGroup.group: themes
                                text: qsTr("Follow system")
                                checked: L.Theme.mode === "system"
                                onClicked: L.Theme.mode = "system"
                            }
                            RadioButton {
                                ButtonGroup.group: themes
                                text: qsTr("Light")
                                checked: L.Theme.mode === "light"
                                onClicked: L.Theme.mode = "light"
                            }
                            RadioButton {
                                ButtonGroup.group: themes
                                text: qsTr("Dark")
                                checked: L.Theme.mode === "dark"
                                onClicked: L.Theme.mode = "dark"
                            }
                        }
                    }
                    Label {
                        Layout.fillWidth: true
                        text: qsTr("The selection is local to this gallery and does not change the desktop theme.")
                        color: L.Theme.secondaryText
                        wrapMode: Text.WordWrap
                    }
                    Item { Layout.preferredHeight: L.Theme.largeSpacing }
                }
            }
        }
    }

    Dialog {
        id: exampleDialog
        anchors.centerIn: parent
        title: qsTr("Lunara UI")
        modal: true
        standardButtons: Dialog.Ok
        Label {
            text: qsTr("This is a native Qt Quick Controls dialog.")
        }
    }
}
