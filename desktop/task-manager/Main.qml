import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Lunara.UI as L

L.AppWindow {
    id: root
    visible: true
    width: 900
    height: 660
    minimumWidth: 700
    minimumHeight: 470
    title: qsTr("Lunara Task Manager")
    property string query: ""
    property int sortColumn: 0
    Component.onCompleted: L.Theme.mode = "dark"
    readonly property var visibleRows: {
        const needle = query.trim().toLowerCase()
        let rows = monitor.processes.filter(p => !needle || p.name.toLowerCase().includes(needle) || String(p.pid).includes(needle))
        return rows.sort((a,b) => sortColumn === 0 ? b.cpu-a.cpu : sortColumn === 1 ? b.rss-a.rss : a.name.localeCompare(b.name))
    }
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: L.Theme.largeSpacing
        spacing: 12
        L.SectionHeading { Layout.fillWidth: true; title: qsTr("Task Manager"); description: qsTr("Live resource usage and running processes") }
        RowLayout {
            Layout.fillWidth: true
            Repeater {
                model: [{name:"CPU", value:monitor.cpu, detail:qsTr("Current interval")},
                        {name:qsTr("Memory"), value:monitor.memory, detail:monitor.memoryLabel},
                        {name:qsTr("System disk"), value:monitor.disk, detail:monitor.diskLabel}]
                L.Card {
                    required property var modelData
                    Layout.fillWidth: true
                    ColumnLayout {
                        width: parent.width
                        Label { text: modelData.name; color: L.Theme.secondaryText }
                        Label { text: modelData.value < 0 ? "—" : modelData.value.toFixed(1)+"%"; font.pixelSize: 24; color:L.Theme.text }
                        ProgressBar { Layout.fillWidth:true; from:0; to:100; value:Math.max(0,modelData.value) }
                        Label { text:modelData.detail; color:L.Theme.secondaryText }
                    }
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            L.InputField { Layout.fillWidth:true; placeholderText:qsTr("Search name or PID"); onTextChanged:root.query=text }
            ComboBox { model:[qsTr("CPU"),qsTr("Memory"),qsTr("Name")]; onCurrentIndexChanged:root.sortColumn=currentIndex; Accessible.name:qsTr("Sort processes") }
            L.ActionButton { text:monitor.paused ? qsTr("Resume") : qsTr("Pause"); onClicked:monitor.paused=!monitor.paused }
            L.ActionButton { text:qsTr("Refresh"); onClicked:monitor.refresh() }
        }
        Label { visible:monitor.error.length>0; text:monitor.error; color:L.Theme.secondaryText }
        RowLayout {
            Layout.fillWidth:true
            Label { Layout.fillWidth:true; text:qsTr("Process") }
            Label { Layout.preferredWidth:76; text:"PID" }
            Label { Layout.preferredWidth:90; text:qsTr("CPU avg.") }
            Label { Layout.preferredWidth:100; text:qsTr("RSS MiB") }
        }
        ListView {
            Layout.fillWidth:true
            Layout.fillHeight:true
            clip:true
            model:root.visibleRows
            ScrollBar.vertical: ScrollBar {}
            delegate: Rectangle {
                required property var modelData
                required property int index
                width:ListView.view.width
                height:32
                color:index%2===0 ? L.Theme.surface : L.Theme.window
                RowLayout {
                    anchors.fill:parent
                    anchors.leftMargin:8
                    Label { Layout.fillWidth:true; text:modelData.name; elide:Text.ElideRight }
                    Label { Layout.preferredWidth:76; text:modelData.pid }
                    Label { Layout.preferredWidth:90; text:modelData.cpu.toFixed(1)+"%" }
                    Label { Layout.preferredWidth:100; text:(modelData.rss/1024).toFixed(1) }
                }
            }
        }
        Label { text:qsTr("%1 processes · CPU per process is lifetime average; RSS is resident memory.").arg(root.visibleRows.length); color:L.Theme.secondaryText; wrapMode:Text.WordWrap; Layout.fillWidth:true }
    }
}
