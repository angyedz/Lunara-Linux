import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC
import org.kde.plasma.plasmoid
import org.kde.plasma.components as PC
import org.kde.kirigami as Kirigami

PlasmoidItem {
    id: root
    property date now: new Date()
    property int monthOffset: 0
    readonly property date shownMonth: new Date(now.getFullYear(), now.getMonth() + monthOffset, 1)
    preferredRepresentation: compactRepresentation
    toolTipMainText: Qt.formatDate(now, Qt.DefaultLocaleLongDate)
    toolTipSubText: Qt.formatTime(now, Qt.DefaultLocaleShortDate)
    Timer {
        interval: 1000
        repeat: true
        running: true
        triggeredOnStart: true
        onTriggered: root.now = new Date()
    }
    compactRepresentation: QQC.AbstractButton {
        id: clock
        Layout.preferredWidth: Math.max(100, clockText.implicitWidth + 18)
        Layout.minimumWidth: Layout.preferredWidth
        Layout.fillHeight: true
        hoverEnabled: true
        Accessible.name: Qt.formatDateTime(root.now, Qt.DefaultLocaleLongDate)
        onClicked: {
            root.monthOffset = 0
            root.expanded = !root.expanded
        }
        background: Rectangle {
            anchors.margins: 2
            radius: 8
            color: clock.down || root.expanded ? "#34475f" :
                   clock.hovered ? "#2a384a" : "transparent"
            border.width: clock.visualFocus ? 1 : 0
            border.color: "#8ab9fb"
            Behavior on color { ColorAnimation { duration: Kirigami.Units.shortDuration } }
        }
        contentItem: Column {
            id: clockText
            anchors.centerIn: parent
            spacing: 0
            PC.Label {
                anchors.horizontalCenter: parent.horizontalCenter
                text: Qt.formatTime(root.now, Qt.DefaultLocaleShortDate)
                font.pixelSize: 15
                font.weight: Font.DemiBold
                color: "#edf2f8"
            }
            PC.Label {
                anchors.horizontalCenter: parent.horizontalCenter
                text: Qt.formatDate(root.now, Qt.DefaultLocaleShortDate)
                font.pixelSize: 10
                color: "#b3bfce"
            }
        }
    }
    fullRepresentation: ColumnLayout {
        Layout.minimumWidth: 280
        Layout.preferredWidth: 300
        Layout.minimumHeight: 290
        Layout.preferredHeight: 320
        spacing: 8
        RowLayout {
            Layout.fillWidth: true
            PC.ToolButton {
                text: "‹"
                Accessible.name: qsTr("Previous month")
                onClicked: root.monthOffset--
            }
            PC.Label {
                Layout.fillWidth: true
                horizontalAlignment: Text.AlignHCenter
                text: Qt.formatDate(root.shownMonth, "MMMM yyyy")
                font.weight: Font.DemiBold
            }
            PC.ToolButton {
                text: "›"
                Accessible.name: qsTr("Next month")
                onClicked: root.monthOffset++
            }
        }
        QQC.DayOfWeekRow { Layout.fillWidth: true; locale: Qt.locale() }
        QQC.MonthGrid {
            Layout.fillWidth: true
            Layout.fillHeight: true
            month: root.shownMonth.getMonth()
            year: root.shownMonth.getFullYear()
            locale: Qt.locale()
            delegate: Rectangle {
                required property var model
                implicitWidth: 34
                implicitHeight: 30
                radius: 7
                readonly property bool today: model.today
                color: today ? "#8ab9fb" : "transparent"
                PC.Label {
                    anchors.centerIn: parent
                    text: model.day
                    color: parent.today ? "#182435" : model.month === root.shownMonth.getMonth() ? "#edf2f8" : "#8492a4"
                    font.weight: parent.today ? Font.DemiBold : Font.Normal
                }
            }
        }
        PC.Button {
            Layout.alignment: Qt.AlignRight
            text: qsTr("Today")
            onClicked: root.monthOffset = 0
        }
    }
}
