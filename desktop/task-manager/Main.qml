import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Lunara.UI as L

L.AppWindow {
    id: root
    visible: true
    width: 960
    height: 720
    minimumWidth: 720
    minimumHeight: 540
    title: qsTr("Lunara Task Manager")
    property string initialTheme: "system"
    property string query: ""
    property int sortColumn: 0
    Component.onCompleted: L.Theme.mode = initialTheme
    readonly property var visibleRows: {
        const needle = query.trim().toLowerCase()
        let rows = monitor.processes.filter(p => !needle || p.name.toLowerCase().includes(needle) || String(p.pid).includes(needle))
        return rows.sort((a,b) => sortColumn === 0 ? b.cpu-a.cpu : sortColumn === 1 ? b.rss-a.rss : a.name.localeCompare(b.name))
    }

    component ColumnTitle: Label {
        color: L.Theme.secondaryText
        font.pixelSize: L.Theme.captionSize
        font.weight: Font.DemiBold
        elide: Text.ElideRight
    }
    component MetricCard: L.Card {
        id: metric
        property string title
        property real value
        property string detail
        glass: true
        padding: 18
        Layout.fillWidth: true
        Layout.preferredWidth: 0
        ColumnLayout {
            width: parent.width
            spacing: 9
            Label {
                Layout.fillWidth: true
                text: metric.title
                color: L.Theme.secondaryText
                font.pixelSize: L.Theme.bodySize
                elide: Text.ElideRight
            }
            Label {
                text: metric.value < 0 ? "—" : metric.value.toFixed(1) + "%"
                font.pixelSize: L.Theme.pageTitleSize
                font.weight: Font.DemiBold
                color: L.Theme.text
            }
            ProgressBar {
                id: meter
                Layout.fillWidth: true
                from: 0
                to: 100
                value: Math.max(0, metric.value)
                Accessible.name: metric.title
                visible: metric.value >= 0
                background: Rectangle {
                    implicitHeight: 6
                    radius: 3
                    color: L.Theme.border
                }
                contentItem: Item {
                    implicitHeight: 6
                    Rectangle {
                        width: meter.visualPosition * parent.width
                        height: parent.height
                        radius: 3
                        color: L.Theme.accent
                    }
                }
            }
            Label {
                Layout.fillWidth: true
                text: metric.detail
                color: L.Theme.secondaryText
                font.pixelSize: L.Theme.captionSize
                wrapMode: Text.WordWrap
            }
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: L.Theme.largeSpacing
        spacing: 18
        L.SectionHeading {
            Layout.fillWidth: true
            title: qsTr("Task Manager")
            description: qsTr("Live resource usage and running processes")
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: 12
            MetricCard { title: qsTr("CPU"); value: monitor.cpu; detail: qsTr("Current interval") }
            MetricCard { title: qsTr("Memory"); value: monitor.memory; detail: monitor.memoryLabel }
            MetricCard { title: qsTr("System disk"); value: monitor.disk; detail: monitor.diskLabel }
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
                        text: qsTr("Processes")
                        font.pixelSize: L.Theme.sectionSize
                        font.weight: Font.DemiBold
                        color: L.Theme.text
                    }
                    Label {
                        text: monitor.paused ? qsTr("Paused") : qsTr("Live")
                        color: monitor.paused ? L.Theme.secondaryText : L.Theme.accent
                        font.pixelSize: L.Theme.captionSize
                    }
                }
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8
                    L.InputField {
                        Layout.fillWidth: true
                        Layout.minimumWidth: 80
                        placeholderText: qsTr("Search name or PID")
                        Accessible.name: placeholderText
                        onTextChanged: root.query = text
                    }
                    ComboBox {
                        Layout.preferredWidth: 104
                        model: [qsTr("CPU"), qsTr("Memory"), qsTr("Name")]
                        onCurrentIndexChanged: root.sortColumn = currentIndex
                        Accessible.name: qsTr("Sort processes")
                    }
                    L.ActionButton { text: monitor.paused ? qsTr("Resume") : qsTr("Pause"); onClicked: monitor.paused = !monitor.paused }
                    L.ActionButton { text: qsTr("Refresh"); onClicked: monitor.refresh() }
                }
                Label {
                    Layout.fillWidth: true
                    visible: monitor.error.length > 0
                    text: monitor.error
                    color: L.Theme.secondaryText
                    wrapMode: Text.WordWrap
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
                        ColumnTitle { Layout.fillWidth: true; text: qsTr("Process") }
                        ColumnTitle { Layout.preferredWidth: 70; text: "PID"; horizontalAlignment: Text.AlignRight }
                        ColumnTitle { Layout.preferredWidth: 90; text: qsTr("CPU avg."); horizontalAlignment: Text.AlignRight }
                        ColumnTitle { Layout.preferredWidth: 90; text: qsTr("RSS MiB"); horizontalAlignment: Text.AlignRight }
                    }
                }
                ListView {
                    id: processes
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    model: root.visibleRows
                    ScrollBar.vertical: ScrollBar {}
                    delegate: Rectangle {
                        id: processRow
                        required property var modelData
                        width: ListView.view.width
                        height: 40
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
                            Label { Layout.fillWidth: true; text: processRow.modelData.name; elide: Text.ElideRight; color: L.Theme.text }
                            Label { Layout.preferredWidth: 70; text: processRow.modelData.pid; horizontalAlignment: Text.AlignRight; color: L.Theme.secondaryText }
                            Label { Layout.preferredWidth: 90; text: processRow.modelData.cpu.toFixed(1)+"%"; horizontalAlignment: Text.AlignRight; color: L.Theme.text }
                            Label { Layout.preferredWidth: 90; text: (processRow.modelData.rss/1024).toFixed(1); horizontalAlignment: Text.AlignRight; color: L.Theme.text }
                        }
                    }
                    Label {
                        anchors.centerIn: parent
                        width: parent.width
                        visible: processes.count === 0
                        text: root.query.trim().length ? qsTr("No matching processes") : qsTr("No processes to display")
                        color: L.Theme.secondaryText
                        horizontalAlignment: Text.AlignHCenter
                        wrapMode: Text.WordWrap
                    }
                }
                Label {
                    Layout.fillWidth: true
                    text: qsTr("%1 processes · CPU per process is lifetime average; RSS is resident memory.").arg(root.visibleRows.length)
                    color: L.Theme.secondaryText
                    font.pixelSize: L.Theme.captionSize
                    wrapMode: Text.WordWrap
                }
            }
        }
    }
}
