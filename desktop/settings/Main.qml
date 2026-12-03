import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Lunara.UI as L

L.AppWindow {
    id: window
    visible: true
    width: 900
    height: 660
    minimumWidth: 680
    minimumHeight: 470
    title: qsTr("Lunara Settings")
    property int page: 0

    readonly property var categories: [
        {title: qsTr("Appearance"), description: qsTr("Colors, icons and fonts"),
         entries: [{title: qsTr("Colors"), id: "kcm_colors"},
                   {title: qsTr("Icons"), id: "kcm_icons"},
                   {title: qsTr("Fonts"), id: "kcm_fonts"}]},
        {title: qsTr("Devices"), description: qsTr("Display, sound and input"),
         entries: [{title: qsTr("Display"), id: "kcm_kscreen"},
                   {title: qsTr("Sound"), id: "kcm_pulseaudio"},
                   {title: qsTr("Keyboard"), id: "kcm_keyboard"},
                   {title: qsTr("Mouse"), id: "kcm_mouse"}]},
        {title: qsTr("Workspace"), description: qsTr("Desktop behavior and windows"),
         entries: [{title: qsTr("Desktop effects"), id: "kcm_kwin_effects"},
                   {title: qsTr("Window decorations"), id: "kcm_kwindecoration"},
                   {title: qsTr("Power management"), id: "kcm_powerdevilprofilesconfig"},
                   {title: qsTr("Autostart"), id: "kcm_autostart"}]},
        {title: qsTr("Connections"), description: qsTr("Network connections"),
         entries: [{title: qsTr("Network connections"), id: "kcm_networkmanagement"}]},
        {title: qsTr("About"), description: qsTr("Information about this computer"), entries: []}
    ]

    RowLayout {
        anchors.fill: parent
        spacing: 0
        Rectangle {
            Layout.fillHeight: true
            Layout.preferredWidth: 220
            color: L.Theme.surface
            ColumnLayout {
                anchors.fill: parent
                anchors.margins: L.Theme.largeSpacing
                spacing: L.Theme.smallSpacing
                Label {
                    text: qsTr("Settings")
                    color: L.Theme.text
                    font.pixelSize: 24
                    font.weight: Font.DemiBold
                }
                Item { Layout.preferredHeight: 8 }
                Repeater {
                    model: window.categories
                    L.NavigationItem {
                        required property int index
                        required property var modelData
                        Layout.fillWidth: true
                        text: modelData.title
                        highlighted: window.page === index
                        onClicked: window.page = index
                    }
                }
                Item { Layout.fillHeight: true }
                Label {
                    text: "Lunara"
                    color: L.Theme.secondaryText
                }
            }
        }
        ScrollView {
            id: scroll
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            contentWidth: availableWidth
            ColumnLayout {
                x: L.Theme.largeSpacing
                y: L.Theme.largeSpacing
                width: scroll.availableWidth - 2 * L.Theme.largeSpacing
                spacing: L.Theme.largeSpacing

                L.SectionHeading {
                    Layout.fillWidth: true
                    title: window.categories[window.page].title
                    description: window.categories[window.page].description
                }
                L.Card {
                    Layout.fillWidth: true
                    visible: window.page !== 4
                    ColumnLayout {
                        width: parent.width
                        spacing: L.Theme.spacing
                        Repeater {
                            model: window.categories[window.page].entries
                            L.SettingRow {
                                id: entry
                                required property var modelData
                                Layout.fillWidth: true
                                title: modelData.title
                                description: settingsBackend.loading ? qsTr("Checking availability…")
                                    : settingsBackend.modules.indexOf(modelData.id) >= 0
                                      ? qsTr("Opens the installed KDE settings module")
                                      : qsTr("Module is not installed")
                                accessory: L.ActionButton {
                                    text: qsTr("Open")
                                    Accessible.name: qsTr("Open %1").arg(entry.title)
                                    enabled: !settingsBackend.loading &&
                                        settingsBackend.modules.indexOf(entry.modelData.id) >= 0
                                    onClicked: settingsBackend.openModule(entry.modelData.id)
                                }
                            }
                        }
                    }
                }
                L.Card {
                    Layout.fillWidth: true
                    visible: window.page === 4
                    ColumnLayout {
                        width: parent.width
                        spacing: L.Theme.spacing
                        Repeater {
                            model: [
                                {label: qsTr("Operating system"), value: settingsBackend.operatingSystem},
                                {label: qsTr("Kernel"), value: settingsBackend.kernel},
                                {label: qsTr("Architecture"), value: settingsBackend.architecture}
                            ]
                            ColumnLayout {
                                required property var modelData
                                Layout.fillWidth: true
                                spacing: 4
                                Label { text: modelData.label; color: L.Theme.secondaryText }
                                Label {
                                    Layout.fillWidth: true
                                    text: modelData.value
                                    color: L.Theme.text
                                    wrapMode: Text.Wrap
                                    font.weight: Font.Medium
                                }
                            }
                        }
                    }
                }
                Label {
                    Layout.fillWidth: true
                    visible: window.page !== 4 && settingsBackend.error.length > 0
                    text: settingsBackend.error
                    color: L.Theme.secondaryText
                    wrapMode: Text.WordWrap
                }
                L.ActionButton {
                    visible: window.page !== 4
                    text: qsTr("Refresh available settings")
                    enabled: !settingsBackend.loading
                    onClicked: settingsBackend.refresh()
                }
                Item { Layout.preferredHeight: L.Theme.largeSpacing }
            }
        }
    }
}
