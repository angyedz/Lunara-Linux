import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Lunara.UI as L
L.AppWindow {
    id: root
    visible: true
    width: 860
    height: 640
    minimumWidth: 650
    minimumHeight: 450
    title: qsTr("Lunara Update")
    property string query: ""
    Component.onCompleted: L.Theme.mode = "dark"
    readonly property var visibleRows: updates.packages.filter(p=>p.name.toLowerCase().includes(query.toLowerCase()))
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: L.Theme.largeSpacing
        spacing: 12
        L.SectionHeading { Layout.fillWidth:true; title:qsTr("Update Manager"); description:qsTr("Understand package changes before installing updates") }
        L.Card {
            Layout.fillWidth:true
            ColumnLayout {
                width:parent.width
                Label {
                    Layout.fillWidth:true
                    font.pixelSize:20
                    color:L.Theme.text
                    text:updates.busy ? qsTr("Calculating update plan…") : updates.error.length ? updates.error :
                        updates.ready ? qsTr("%1 package changes in the cached APT plan").arg(updates.packages.length) : qsTr("Not checked")
                    wrapMode:Text.WordWrap
                }
                Label {
                    Layout.fillWidth:true
                    text:qsTr("Preview only. This does not refresh repository indexes or install packages. A zero-change plan is not a guarantee that your system is up to date.")
                    color:L.Theme.secondaryText
                    wrapMode:Text.WordWrap
                }
                BusyIndicator { running:updates.busy; visible:running }
                RowLayout {
                    L.ActionButton { text:qsTr("Check cached plan"); primary:true; enabled:!updates.busy; onClicked:updates.check() }
                    L.ActionButton { text:qsTr("Cancel"); visible:updates.busy; onClicked:updates.cancel() }
                    L.ActionButton { text:qsTr("APT details"); enabled:updates.report.length>0; onClicked:details.open() }
                }
            }
        }
        L.InputField { Layout.fillWidth:true; placeholderText:qsTr("Search packages"); onTextChanged:root.query=text }
        RowLayout {
            Layout.fillWidth:true
            Label { Layout.fillWidth:true; text:qsTr("Package") }
            Label { Layout.preferredWidth:120; text:qsTr("Installed") }
            Label { Layout.preferredWidth:120; text:qsTr("Candidate") }
            Label { Layout.preferredWidth:76; text:qsTr("Action") }
        }
        ListView {
            Layout.fillWidth:true
            Layout.fillHeight:true
            clip:true
            model:root.visibleRows
            ScrollBar.vertical: ScrollBar {}
            delegate:Rectangle {
                required property var modelData
                required property int index
                width:ListView.view.width
                height:36
                color:index%2===0 ? L.Theme.surface : L.Theme.window
                RowLayout {
                    anchors.fill:parent
                    anchors.leftMargin:8
                    Label { Layout.fillWidth:true; text:modelData.name; elide:Text.ElideRight }
                    Label { Layout.preferredWidth:120; text:modelData.installed||"—"; elide:Text.ElideRight }
                    Label { Layout.preferredWidth:120; text:modelData.candidate||"—"; elide:Text.ElideRight }
                    Label { Layout.preferredWidth:76; text:modelData.action; color:modelData.action==="remove"?"#f08e95":L.Theme.accent }
                }
            }
        }
        Label { text:updates.checkedAt ? qsTr("Plan checked: %1").arg(updates.checkedAt) : ""; color:L.Theme.secondaryText }
    }
    Dialog {
        id:details
        title:qsTr("APT simulation output")
        width:Math.min(root.width-40,740)
        height:Math.min(root.height-40,520)
        anchors.centerIn:parent
        modal:true
        standardButtons:Dialog.Close
        ScrollView {
            anchors.fill:parent
            TextArea { text:updates.report; readOnly:true; selectByMouse:true; wrapMode:TextEdit.Wrap; font.family:"monospace" }
        }
    }
}
