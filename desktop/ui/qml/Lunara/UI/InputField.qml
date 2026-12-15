import QtQuick
import QtQuick.Controls as C

C.TextField {
    id: control
    padding: 10
    leftPadding: 12
    color: Theme.text
    placeholderTextColor: Theme.secondaryText
    selectByMouse: true
    ContextMenu {
        id: editingMenu
        objectName: "lunaraInputContextMenu"
        parent: control
        C.Action {
            text: qsTr("Cut")
            enabled: !control.readOnly && control.selectedText.length > 0
            onTriggered: control.cut()
        }
        C.Action {
            text: qsTr("Copy")
            enabled: control.selectedText.length > 0
            onTriggered: control.copy()
        }
        C.Action {
            text: qsTr("Paste")
            enabled: control.canPaste
            onTriggered: control.paste()
        }
        C.Action {
            text: qsTr("Select all")
            enabled: control.length > 0
            onTriggered: control.selectAll()
        }
    }
    TapHandler {
        acceptedButtons: Qt.RightButton
        onTapped: (point) => editingMenu.popup(point.position)
    }
    Shortcut {
        sequences: ["Shift+F10", "Menu"]
        enabled: control.activeFocus
        onActivated: editingMenu.popup(Qt.point(0, control.height))
    }
    background: Rectangle {
        implicitWidth: 160
        implicitHeight: 38
        radius: 9
        color: Theme.glassField
        border.width: control.activeFocus ? 2 : 1
        border.color: control.activeFocus ? Theme.accent : Theme.glassBorder
        opacity: control.enabled ? 1 : 0.5
        Rectangle {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: 1
            height: 1
            radius: 1
            color: Theme.glassHighlight
        }
    }
}
