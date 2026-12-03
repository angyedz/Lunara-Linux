import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtTest
import Lunara.UI as L

Item {
    width: 640
    height: 480

    Component {
        id: windowComponent
        L.AppWindow { width: 320; height: 240 }
    }

    L.Card {
        id: card
        width: 400
        ColumnLayout {
            width: parent.width
            L.SectionHeading {
                Layout.fillWidth: true
                title: "Test heading"
                description: "Test description"
            }
            L.SettingRow {
                id: row
                Layout.fillWidth: true
                title: "Test control"
                accessory: Switch { Accessible.name: "Test control" }
            }
        }
    }

    TestCase {
        name: "LunaraFoundation"
        when: windowShown

        function cleanup() {
            L.Theme.mode = "system"
        }

        function test_palette_updates() {
            const window = createTemporaryObject(windowComponent, null)
            verify(window !== null)
            L.Theme.mode = "dark"
            verify(L.Theme.dark)
            compare(window.palette.window, L.Theme.window)
            compare(window.palette.highlight, L.Theme.accent)
            const darkWindow = window.palette.window.toString()
            compare(darkWindow, "#1b2028")
            L.Theme.mode = "light"
            verify(!L.Theme.dark)
            tryCompare(window.palette, "window", L.Theme.window)
            compare(window.palette.window.toString(), "#f1f3f6")
            verify(window.palette.window.toString() !== darkWindow)
            compare(window.palette.windowText, L.Theme.text)
        }

        function test_native_switch() {
            tryVerify(function() { return row.accessoryItem !== null })
            const control = row.accessoryItem
            control.checked = false
            mouseClick(control)
            compare(control.checked, true)
            control.forceActiveFocus()
            keyClick(Qt.Key_Space)
            compare(control.checked, false)
            control.enabled = false
            mouseClick(control)
            compare(control.checked, false)
            control.enabled = true
        }

        function test_layout() {
            verify(card.implicitHeight > 0)
            verify(row.height >= 48)
            verify(row.accessoryItem.width > 0)
        }
    }
}
