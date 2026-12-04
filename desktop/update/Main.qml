import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Lunara.UI as L

L.AppWindow {
    id: root
    visible: true
    width: 960
    height: 720
    minimumWidth: 700
    minimumHeight: 560
    title: qsTr("Lunara Update")
    property string initialTheme: "system"
    property string query: ""
    Component.onCompleted: L.Theme.mode = initialTheme
    readonly property var visibleRows: updates.packages.filter(p => p.name.toLowerCase().includes(query.trim().toLowerCase()))

    component ColumnTitle: Label {
        color: L.Theme.secondaryText
        font.pixelSize: L.Theme.captionSize
        font.weight: Font.DemiBold
        elide: Text.ElideRight
    }
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: L.Theme.largeSpacing
        spacing: 18
        L.SectionHeading {
            Layout.fillWidth: true
            title: qsTr("Update Manager")
            description: qsTr("Understand package changes before installing updates")
        }
        L.Card {
            glass: true
            Layout.fillWidth: true
            ColumnLayout {
                width: parent.width
                spacing: 12
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 14
                    Rectangle {
                        Layout.preferredWidth: 54
                        Layout.preferredHeight: 54
                        radius: 12
                        color: L.Theme.selectedSurface
                        Label {
                            anchors.centerIn: parent
                            text: "↻"
                            color: L.Theme.accent
                            font.pixelSize: 32
                        }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 4
                        Label {
                            Layout.fillWidth: true
                            text: qsTr("Cached APT plan")
                            color: L.Theme.secondaryText
                            font.pixelSize: L.Theme.captionSize
                        }
                        Label {
                            Layout.fillWidth: true
                            font.pixelSize: L.Theme.sectionSize + 4
                            font.weight: Font.DemiBold
                            color: L.Theme.text
                            text: updates.busy ? qsTr("Calculating update plan…") : updates.error.length ? updates.error :
                                updates.ready ? qsTr("%1 package changes").arg(updates.packages.length) : qsTr("Not checked")
                            wrapMode: Text.WordWrap
                        }
                    }
                    BusyIndicator { running: updates.busy; visible: running }
                }
                Label {
                    Layout.fillWidth: true
                    text: qsTr("Preview only. This does not refresh repository indexes or install packages. A zero-change plan is not a guarantee that your system is up to date.")
                    color: L.Theme.secondaryText
                    wrapMode: Text.WordWrap
                }
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8
                    L.ActionButton { text: qsTr("Check cached plan"); primary: true; enabled: !updates.busy; onClicked: updates.check() }
                    L.ActionButton { text: qsTr("Cancel"); visible: updates.busy; onClicked: updates.cancel() }
                    L.ActionButton { text: qsTr("APT details"); enabled: updates.report.length > 0; onClicked: details.open() }
                    Item { Layout.fillWidth: true }
                }
            }
        }
        L.Card {
            glass: true
            padding: 16
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: 160
            ColumnLayout {
                anchors.fill: parent
                spacing: 12
                RowLayout {
                    Layout.fillWidth: true
                    Label {
                        Layout.fillWidth: true
                        text: qsTr("Package changes")
                        color: L.Theme.text
                        font.pixelSize: L.Theme.sectionSize
                        font.weight: Font.DemiBold
                    }
                    Label {
                        visible: updates.ready
                        text: qsTr("%1 of %2").arg(root.visibleRows.length).arg(updates.packages.length)
                        color: L.Theme.secondaryText
                        font.pixelSize: L.Theme.captionSize
                    }
                }
                L.InputField {
                    Layout.fillWidth: true
                    placeholderText: qsTr("Search packages")
                    Accessible.name: placeholderText
                    onTextChanged: root.query = text
                }
                Rectangle {
                    Layout.fillWidth: true
                    implicitHeight: 36
                    radius: 7
                    color: L.Theme.field
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 12
                        anchors.rightMargin: 20
                        spacing: 12
                        ColumnTitle { Layout.fillWidth: true; text: qsTr("Package") }
                        ColumnTitle { Layout.preferredWidth: 120; text: qsTr("Installed") }
                        ColumnTitle { Layout.preferredWidth: 120; text: qsTr("Candidate") }
                        ColumnTitle { Layout.preferredWidth: 76; text: qsTr("Action") }
                    }
                }
                ListView {
                    id: packages
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    model: root.visibleRows
                    ScrollBar.vertical: ScrollBar {}
                    delegate: Rectangle {
                        id: packageRow
                        required property var modelData
                        width: ListView.view.width
                        height: 42
                        radius: 6
                        color: rowHover.hovered ? L.Theme.hoverSurface : "transparent"
                        HoverHandler { id: rowHover }
                        Rectangle {
                            anchors.bottom: parent.bottom
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.leftMargin: 12
                            anchors.rightMargin: 20
                            height: 1
                            color: L.Theme.border
                            opacity: 0.6
                        }
                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 12
                            anchors.rightMargin: 20
                            spacing: 12
                            Label { Layout.fillWidth: true; text: packageRow.modelData.name; elide: Text.ElideRight; color: L.Theme.text }
                            Label { Layout.preferredWidth: 120; text: packageRow.modelData.installed || "—"; elide: Text.ElideRight; color: L.Theme.secondaryText }
                            Label { Layout.preferredWidth: 120; text: packageRow.modelData.candidate || "—"; elide: Text.ElideRight; color: L.Theme.text }
                            Label {
                                Layout.preferredWidth: 76
                                text: packageRow.modelData.action === "remove" ? qsTr("Remove") : packageRow.modelData.action === "install" ? qsTr("Install") : qsTr("Upgrade")
                                color: packageRow.modelData.action === "remove" ? (L.Theme.dark ? "#f08e95" : "#a32232") : L.Theme.accent
                                font.pixelSize: L.Theme.captionSize
                                font.weight: Font.Medium
                                elide: Text.ElideRight
                            }
                        }
                        ToolTip.visible: rowHover.hovered
                        ToolTip.delay: 700
                        ToolTip.text: packageRow.modelData.name + "\n" + qsTr("Installed: %1").arg(packageRow.modelData.installed || "—") + "\n" + qsTr("Candidate: %1").arg(packageRow.modelData.candidate || "—")
                    }
                    Label {
                        anchors.centerIn: parent
                        width: parent.width
                        visible: packages.count === 0
                        text: updates.busy ? qsTr("Calculating…") : !updates.ready ? qsTr("No completed plan to display") : root.query.trim().length ? qsTr("No matching packages") : qsTr("No changes in the cached plan")
                        color: L.Theme.secondaryText
                        horizontalAlignment: Text.AlignHCenter
                        wrapMode: Text.WordWrap
                    }
                }
                Label {
                    Layout.fillWidth: true
                    text: updates.checkedAt ? qsTr("Plan checked: %1").arg(updates.checkedAt) : qsTr("Cached repository data only")
                    color: L.Theme.secondaryText
                    font.pixelSize: L.Theme.captionSize
                    wrapMode: Text.WordWrap
                }
            }
        }
    }
    Dialog {
        id: details
        title: qsTr("APT simulation output")
        width: Math.min(root.width-40,740)
        height: Math.min(root.height-40,520)
        anchors.centerIn: parent
        modal: true
        standardButtons: Dialog.Close
        ScrollView {
            anchors.fill: parent
            TextArea { text: updates.report; readOnly: true; selectByMouse: true; wrapMode: TextEdit.Wrap; font.family: "monospace" }
        }
    }
}
