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
                accessory: L.Toggle { Accessible.name: "Test control" }
            }
        }
    }

    L.ActionButton {
        id: action
        y: 180
        text: "Action"
        primary: true
    }
    SignalSpy { id: actionSpy; target: action; signalName: "clicked" }
    L.InputField { id: field; y: 240; width: 220 }
    L.ValueSlider { id: slider; y: 300; width: 220; from: 0; to: 10; stepSize: 1 }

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
            compare(darkWindow, "#171b27")
            L.Theme.mode = "light"
            verify(!L.Theme.dark)
            tryCompare(window.palette, "window", L.Theme.window)
            compare(window.palette.window.toString(), "#f3f5f8")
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

        function test_action_and_input() {
            actionSpy.clear()
            mouseClick(action)
            compare(actionSpy.count, 1)
            action.forceActiveFocus()
            keyClick(Qt.Key_Space)
            compare(actionSpy.count, 2)
            action.enabled = false
            mouseClick(action)
            compare(actionSpy.count, 2)
            action.enabled = true
            field.text = ""
            field.forceActiveFocus()
            for (const letter of "lunara")
                keyClick(letter)
            compare(field.text, "lunara")
        }

        function test_edit_context_menu_follows_palette() {
            const menu = findChild(field, "lunaraInputContextMenu")
            verify(menu !== null)
            field.text = "Lunara"
            field.select(0, 3)
            L.Theme.mode = "dark"
            mouseClick(field, 28, 12, Qt.RightButton)
            tryCompare(menu, "opened", true)
            compare(menu.background.color, L.Theme.surface)
            compare(menu.actionAt(1).enabled, true)
            menu.actionAt(3).trigger()
            compare(field.selectedText, "Lunara")
            L.Theme.mode = "light"
            compare(menu.background.color, L.Theme.surface)
            compare(menu.background.color.toString(), "#ffffff")
            keyClick(Qt.Key_Escape)
            tryCompare(menu, "opened", false)
            field.forceActiveFocus()
            keyClick(Qt.Key_F10, Qt.ShiftModifier)
            tryCompare(menu, "opened", true)
            keyClick(Qt.Key_Escape)
            tryCompare(menu, "opened", false)
        }

        function test_slider_keyboard() {
            slider.value = 5
            slider.forceActiveFocus()
            keyClick(Qt.Key_Right)
            compare(slider.value, 6)
            keyClick(Qt.Key_Left)
            compare(slider.value, 5)
        }

        function test_typography_and_elevation() {
            verify(L.Theme.captionSize < L.Theme.bodySize)
            verify(L.Theme.bodySize < L.Theme.sectionSize)
            verify(L.Theme.sectionSize < L.Theme.pageTitleSize)
            verify(L.Theme.pageTitleSize < L.Theme.displaySize)
            verify(L.Theme.largeSpacing > L.Theme.spacing)
            const height = card.implicitHeight
            card.glass = true
            compare(card.implicitHeight, height)
            L.Theme.mode = "dark"
            verify(L.Theme.shadowNear.a > L.Theme.shadowFar.a)
            L.Theme.mode = "light"
            verify(L.Theme.shadowNear.a > L.Theme.shadowFar.a)
            card.glass = false
        }

        function test_layout() {
            verify(card.implicitHeight > 0)
            verify(row.height >= 48)
            verify(row.accessoryItem.width > 0)
        }
    }
}
