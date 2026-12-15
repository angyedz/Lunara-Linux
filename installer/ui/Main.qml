import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Lunara.UI as L

L.AppWindow {
    id: root
    width: 1020
    height: 680
    minimumWidth: 780
    minimumHeight: 560
    visible: true
    title: qsTr("Lunara Setup Preview")
    property int captureStep: -1
    property int step: 0
    property string profile: "ready-to-use"
    property string target: "defer"
    property bool copied: false
    readonly property bool planReady: installerPlanner.plan.schema === 1
    readonly property var planTarget: installerPlanner.plan.target || ({})
    readonly property var steps: [
        {title:qsTr("System"), hint:qsTr("Profile and language")},
        {title:qsTr("Storage"), hint:qsTr("Choose a planning target")},
        {title:qsTr("Review"), hint:qsTr("Inspect the dry-run plan")}
    ]

    Component.onCompleted: {
        L.Theme.mode = captureStep >= 0 ? "dark" : "system"
        if (captureStep > 0) {
            target = "fixture-vda"
            nextStep()
            if (captureStep === 2) nextStep()
        }
    }

    function nextStep() {
        if (step < 2) {
            ++step
            if (sectionScroll.contentItem) sectionScroll.contentItem.contentY = 0
            if (step === 2) {
                copied = false
                installerPlanner.generate(profile, locale.currentValue, keyboard.currentValue, target)
            }
        }
    }

    function previousStep() {
        if (step > 0) {
            --step
            if (sectionScroll.contentItem) sectionScroll.contentItem.contentY = 0
        }
    }

    component MetaLabel: Label {
        color: L.Theme.secondaryText
        font.pixelSize: L.Theme.captionSize
        wrapMode: Text.WordWrap
        textFormat: Text.PlainText
    }

    component Answer: ColumnLayout {
        id: answer
        property string key
        property string value
        Layout.fillWidth: true
        Layout.preferredWidth: 0
        spacing: 5
        MetaLabel { Layout.fillWidth: true; text: answer.key }
        Label {
            Layout.fillWidth: true; color: L.Theme.text; text: answer.value
            font.weight: Font.DemiBold; wrapMode: Text.Wrap
            textFormat: Text.PlainText
        }
    }

    component Rule: Rectangle {
        Layout.fillWidth: true
        implicitHeight: 1
        color: L.Theme.border
    }

    component Choice: ItemDelegate {
        id: choice
        property string heading
        property string detail
        property string tag
        property bool selected
        Layout.fillWidth: true
        Layout.preferredWidth: 0
        Layout.fillHeight: true
        padding: 14
        implicitHeight: Math.max(100, implicitContentHeight + topPadding + bottomPadding)
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        Accessible.name: heading
        Accessible.description: selected ? qsTr("Selected. %1").arg(detail) : detail
        highlighted: selected
        background: Rectangle {
            radius: L.Theme.radius
            color: choice.selected ? L.Theme.selectedSurface : choice.hovered ? L.Theme.hoverSurface : L.Theme.surface
            border.width: choice.visualFocus ? 2 : 1
            border.color: choice.visualFocus || choice.selected ? L.Theme.accent : L.Theme.border
        }
        contentItem: ColumnLayout {
            spacing: 7
            RowLayout {
                Layout.fillWidth: true
                MetaLabel {
                    Layout.fillWidth: true
                    color: choice.selected ? L.Theme.accent : L.Theme.secondaryText
                    font.weight: Font.DemiBold
                    text: choice.tag
                }
                Rectangle {
                    Layout.preferredWidth: 15
                    Layout.preferredHeight: 15
                    radius: 8
                    color: "transparent"
                    border.color: choice.selected ? L.Theme.accent : L.Theme.secondaryText
                    Rectangle {
                        anchors.centerIn: parent; width: 7; height: 7; radius: 4
                        color: L.Theme.accent; visible: choice.selected
                    }
                }
            }
            Label {
                Layout.fillWidth: true; text: choice.heading; color: L.Theme.text
                font.pixelSize: L.Theme.subtitleSize; font.weight: Font.DemiBold
                wrapMode: Text.WordWrap
            }
            MetaLabel { Layout.fillWidth: true; text: choice.detail }
            Item { Layout.fillHeight: true }
        }
    }

    component PlanCombo: ComboBox {
        id: field
        Layout.fillWidth: true
        focusPolicy: Qt.StrongFocus
        hoverEnabled: true
        implicitHeight: 34
        leftPadding: 10
        rightPadding: 28
        font.pixelSize: L.Theme.bodySize
        contentItem: Text {
            text: field.displayText
            color: L.Theme.text
            font: field.font
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
        }
        indicator: Label {
            x: field.mirrored ? 10 : field.width - width - 10
            anchors.verticalCenter: parent.verticalCenter
            text: "▾"
            color: L.Theme.secondaryText
        }
        background: Rectangle {
            radius: 7
            color: field.down || field.hovered ? L.Theme.hoverSurface : L.Theme.field
            border.width: field.visualFocus ? 2 : 1
            border.color: field.visualFocus ? L.Theme.accent : L.Theme.border
        }
    }

    component StageHeading: ColumnLayout {
        id: heading
        property string name
        property string intro
        Layout.fillWidth: true
        spacing: 6
        MetaLabel {
            Layout.fillWidth: true
            color: L.Theme.accent
            font.weight: Font.DemiBold
            text: qsTr("STEP %1 OF %2").arg(root.step + 1).arg(root.steps.length)
        }
        Label {
            Layout.fillWidth: true; text: heading.name; color: L.Theme.text
            font.pixelSize: 33; font.weight: Font.DemiBold; wrapMode: Text.WordWrap
            Accessible.role: Accessible.Heading
        }
        MetaLabel { Layout.fillWidth: true; text: heading.intro; font.pixelSize: L.Theme.bodySize }
    }

    RowLayout {
        anchors.fill: parent
        spacing: 0
        Rectangle {
            Layout.fillHeight: true
            Layout.preferredWidth: root.width < 900 ? 186 : 220
            color: L.Theme.sidebar
            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 16
                spacing: 16
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8
                    Image {
                        source: "qrc:/assets/logo.svg"
                        Layout.preferredWidth: 30; Layout.preferredHeight: 30
                        sourceSize.width: 42; sourceSize.height: 42
                    }
                    Label {
                        Layout.fillWidth: true; color: L.Theme.text
                        text: qsTr("Lunara Setup"); font.pixelSize: 19; font.weight: Font.DemiBold
                        wrapMode: Text.WordWrap
                    }
                }
                Rule {}
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 7
                    Repeater {
                        model: root.steps
                        Pane {
                            id: stepCard
                            required property int index
                            required property var modelData
                            Layout.fillWidth: true
                            padding: 8
                            background: Rectangle {
                                radius: 8
                                color: stepCard.index === root.step ? L.Theme.selectedSurface : "transparent"
                            }
                            contentItem: RowLayout {
                                spacing: 8
                                Rectangle {
                                    Layout.alignment: Qt.AlignTop
                                    Layout.preferredWidth: 24; Layout.preferredHeight: 24; radius: 12
                                    color: stepCard.index === root.step ? L.Theme.accent : L.Theme.field
                                    border.color: stepCard.index === root.step ? L.Theme.accent : L.Theme.border
                                    Label {
                                        anchors.centerIn: parent; text: stepCard.index + 1
                                        font.pixelSize: 12; font.weight: Font.DemiBold
                                        color: stepCard.index === root.step ? L.Theme.onAccent : L.Theme.secondaryText
                                    }
                                }
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 3
                                    Label {
                                        Layout.fillWidth: true; text: stepCard.modelData.title; color: L.Theme.text
                                        font.weight: Font.DemiBold; wrapMode: Text.WordWrap
                                    }
                                    MetaLabel { Layout.fillWidth: true; text: stepCard.modelData.hint }
                                }
                            }
                        }
                    }
                }
                Item { Layout.fillHeight: true }
                Rule {}
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 5
                    Label {
                        Layout.fillWidth: true; text: qsTr("Planning only"); color: L.Theme.accent
                        font.weight: Font.DemiBold; wrapMode: Text.WordWrap
                    }
                    MetaLabel { Layout.fillWidth: true; text: qsTr("No disk detection, formatting or installation.") }
                }
            }
        }
        Rectangle { Layout.fillHeight: true; Layout.preferredWidth: 1; color: L.Theme.border }
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0
            ScrollView {
                id: sectionScroll
                Layout.fillWidth: true; Layout.fillHeight: true
                clip: true
                contentWidth: availableWidth
                contentHeight: body.implicitHeight + 2 * body.y
                ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
                ColumnLayout {
                    id: body
                    x: (sectionScroll.availableWidth - width) / 2
                    y: 28
                    width: Math.min(780, Math.max(0, sectionScroll.availableWidth - 56))
                    spacing: 20

                    StageHeading {
                        visible: root.step === 0
                        name: qsTr("Make Lunara yours")
                        intro: qsTr("Choose a system profile and regional settings for this plan.")
                    }
                    GridLayout {
                        Layout.fillWidth: true; visible: root.step === 0
                        columns: width < 440 ? 1 : 2
                        columnSpacing: 12; rowSpacing: 10
                        Choice {
                            tag: qsTr("DESKTOP"); heading: qsTr("Ready to use")
                            detail: qsTr("Start with KDE Plasma and a curated set of essentials.")
                            selected: root.profile === "ready-to-use"
                            onClicked: root.profile = "ready-to-use"
                        }
                        Choice {
                            tag: qsTr("MINIMAL BASE"); heading: qsTr("Build my system")
                            detail: qsTr("Plan a smaller base and choose your own desktop and apps later.")
                            selected: root.profile === "build-my-system"
                            onClicked: root.profile = "build-my-system"
                        }
                    }
                    L.Card {
                        Layout.fillWidth: true
                        visible: root.step === 0
                        ColumnLayout {
                            width: parent.width; spacing: 10
                            Label { text: qsTr("Language & keyboard"); color: L.Theme.text; font.weight: Font.DemiBold }
                            GridLayout {
                                Layout.fillWidth: true
                                columns: width < 350 ? 1 : 2
                                columnSpacing: 14; rowSpacing: 10
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    MetaLabel { text: qsTr("System language") }
                                    PlanCombo {
                                        id: locale
                                        Layout.fillWidth: true
                                        textRole: "name"; valueRole: "code"
                                        Accessible.name: qsTr("System language")
                                        model: [
                                            {name:qsTr("English (United States)"),code:"en_US.UTF-8"},
                                            {name:qsTr("Russian"),code:"ru_RU.UTF-8"},
                                            {name:qsTr("German"),code:"de_DE.UTF-8"}
                                        ]
                                    }
                                }
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    MetaLabel { text: qsTr("Keyboard layout") }
                                    PlanCombo {
                                        id: keyboard
                                        Layout.fillWidth: true
                                        textRole: "name"; valueRole: "code"
                                        Accessible.name: qsTr("Keyboard layout")
                                        model: [
                                            {name:qsTr("US English"),code:"us"},
                                            {name:qsTr("Russian"),code:"ru"},
                                            {name:qsTr("German"),code:"de"}
                                        ]
                                    }
                                }
                            }
                            MetaLabel { Layout.fillWidth: true; text: qsTr("These choices describe the planned system. They do not change this session.") }
                        }
                    }

                    StageHeading {
                        visible: root.step === 1
                        name: qsTr("Plan your storage")
                        intro: qsTr("Keep the target undecided, or describe the disposable test VM used by Lunara.")
                    }
                    ColumnLayout {
                        Layout.fillWidth: true; visible: root.step === 1
                        spacing: 10
                        Choice {
                            tag: qsTr("RECOMMENDED"); heading: qsTr("Decide later")
                            detail: qsTr("Do not put a disk in the plan. No device will be inspected.")
                            selected: root.target === "defer"
                            onClicked: root.target = "defer"
                        }
                        Choice {
                            tag: qsTr("DEVELOPMENT FIXTURE"); heading: qsTr("Disposable QEMU disk")
                            detail: qsTr("Records the fixed path /dev/vda and serial lunara-install-ci as hints. It does not check or select an actual disk.")
                            selected: root.target === "fixture-vda"
                            onClicked: root.target = "fixture-vda"
                        }
                    }

                    StageHeading {
                        visible: root.step === 2
                        name: qsTr("Review your plan")
                        intro: qsTr("Check what the shared planner returned before you copy it.")
                    }
                    L.Card {
                        Layout.fillWidth: true
                        visible: root.step === 2
                        ColumnLayout {
                            width: parent.width; spacing: 10
                            Label {
                                Layout.fillWidth: true; color: L.Theme.accent; font.weight: Font.DemiBold
                                text: root.planReady ? qsTr("Read-only plan ready") :
                                      installerPlanner.busy ? qsTr("Generating plan…") : qsTr("No plan available")
                                wrapMode: Text.WordWrap
                            }
                            MetaLabel {
                                Layout.fillWidth: true
                                text: installerPlanner.error || qsTr("This preview cannot inspect disks or authorize changes. No installation was attempted.")
                            }
                        }
                    }
                    L.Card {
                        Layout.fillWidth: true
                        visible: root.step === 2 && root.planReady
                        ColumnLayout {
                            width: parent.width; spacing: 12
                            RowLayout {
                                Layout.fillWidth: true
                                Answer { key: qsTr("Profile"); value: installerPlanner.plan.profile === "build-my-system" ? qsTr("Build my system") : qsTr("Ready to use") }
                                Answer { key: qsTr("System language"); value: root.planReady ? locale.currentText : "" }
                                Answer { key: qsTr("Keyboard layout"); value: root.planReady ? keyboard.currentText : "" }
                            }
                            Rule {}
                            RowLayout {
                                Layout.fillWidth: true
                                Answer { key: qsTr("Target hint"); value: root.planTarget.path_hint || qsTr("Not selected") }
                                Answer { key: qsTr("Expected serial"); value: root.planTarget.expected_serial || qsTr("Not applicable") }
                                Answer { key: qsTr("Device checked"); value: qsTr("No") }
                            }
                        }
                    }
                }
            }
            Rectangle {
                Layout.fillWidth: true
                implicitHeight: 66
                color: L.Theme.sidebar
                Rectangle { anchors.top: parent.top; width: parent.width; height: 1; color: L.Theme.border }
                RowLayout {
                    anchors.fill: parent
                    anchors.margins: 15
                    L.ActionButton {
                        text: root.step === 0 ? qsTr("Close") : qsTr("Back")
                        enabled: !installerPlanner.busy
                        onClicked: root.step === 0 ? root.close() : root.previousStep()
                    }
                    Item { Layout.fillWidth: true }
                    MetaLabel { visible: root.step === 2 && root.copied; text: qsTr("Copied") }
                    L.ActionButton {
                        text: root.step < 2 ? qsTr("Continue") : qsTr("Copy plan")
                        primary: true
                        enabled: root.step < 2 || root.planReady
                        onClicked: {
                            if (root.step < 2) root.nextStep()
                            else {
                                installerPlanner.copyPlan()
                                root.copied = true
                            }
                        }
                    }
                }
            }
        }
    }
}
