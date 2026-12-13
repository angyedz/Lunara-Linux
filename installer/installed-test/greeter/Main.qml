import QtQuick
import QtQuick.Controls
import QtQuick.Window

Rectangle {
    id: screen
    width: 800
    height: 600
    color: "#171c2a"
    property int sessionIndex: -1
    property bool announced: false
    property bool submitting: false

    // Resolve the actual Plasma X11 desktop entry, not last-used heuristics.
    Repeater {
        model: sessionModel
        delegate: Item {
            required property string file
            required property int index
            Component.onCompleted: {
                if (file === "/usr/share/xsessions/plasmax11.desktop"
                    || file === "plasmax11.desktop")
                    screen.sessionIndex = index
            }
        }
    }

    Column {
        anchors.centerIn: parent
        spacing: 12
        Label {
            text: "Lunara VM test: lunara-install"
            color: "white"
        }
        TextField {
            id: password
            width: 300
            echoMode: TextInput.Password
            enabled: screen.sessionIndex >= 0 && !screen.submitting
            focus: true
            placeholderText: "Password"
            onAccepted: {
                if (text.length > 0 && screen.sessionIndex >= 0
                    && activeFocus && !screen.submitting) {
                    const supplied = text
                    text = ""
                    screen.submitting = true
                    sddm.login("lunara-install", supplied, screen.sessionIndex)
                }
            }
        }
        Label {
            id: feedback
            text: screen.sessionIndex < 0 ? "Plasma X11 unavailable" : ""
            color: "white"
        }
    }

    Connections {
        target: sddm
        function onLoginFailed() {
            screen.submitting = false
            feedback.text = "Login failed"
            password.forceActiveFocus()
        }
    }

    Timer {
        interval: 200
        repeat: true
        running: !screen.announced
        onTriggered: {
            if (screen.sessionIndex < 0 || !screen.Window.window
                || !screen.Window.window.visible || !screen.Window.window.active)
                return
            password.forceActiveFocus()
            if (password.activeFocus) {
                screen.announced = true
                console.log("LUNARA_FIXTURE_PASSWORD_FIELD_FOCUSED")
            }
        }
    }
}
