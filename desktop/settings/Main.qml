import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Lunara.UI as L

L.AppWindow {
    id: window
    visible: true
    width: 1060
    height: 720
    minimumWidth: 760
    minimumHeight: 540
    title: qsTr("Lunara Settings")
    property string initialPage: "appearance"
    property string initialTheme: "system"
    property string page: initialPage
    property string query: ""
    Component.onCompleted: L.Theme.mode = initialTheme

    // Real KCM identifiers from the installed KDE module catalogue.
    readonly property var groups: [
        {title: qsTr("Personalization"), entries:[
            {id:"appearance", title:qsTr("Appearance"), description:qsTr("Make your desktop feel like home."), items:[
                ["kcm_lookandfeel",qsTr("Global theme"),qsTr("Apply a coordinated desktop appearance")],
                ["kcm_desktoptheme",qsTr("Plasma style"),qsTr("Panels, widgets and popups")],
                ["kcm_colors",qsTr("Colors and accent"),qsTr("Detailed system color settings")],
                ["kcm_icons",qsTr("Icons"),qsTr("Application and system icon themes")],
                ["kcm_fonts",qsTr("Fonts"),qsTr("Typography and text rendering")],
                ["kcm_cursortheme",qsTr("Cursor"),qsTr("Pointer appearance and size")]]},
            {id:"wallpaper", title:qsTr("Background"), description:qsTr("Choose your desktop wallpaper."), items:[["kcm_wallpaper",qsTr("Wallpaper"),qsTr("Images and background modes")]]},
            {id:"workspace", title:qsTr("Workspace"), description:qsTr("Windows, desktop behavior and motion."),items:[
                ["kcm_kwindecoration",qsTr("Window decorations"),qsTr("Title bars and borders")],
                ["kcm_animations",qsTr("Animations"),qsTr("Motion preferences")],
                ["kcm_kwin_effects",qsTr("Desktop effects"),qsTr("Compositing and visual effects")],
                ["kcm_workspace",qsTr("Desktop behavior"),qsTr("General workspace preferences")],
                ["kcm_kwin_virtualdesktops",qsTr("Virtual desktops"),qsTr("Organize your workspaces")],
                ["kcm_kwinoptions",qsTr("Window behavior"),qsTr("Focus and window actions")]]}]},
        {title:qsTr("Hardware"),entries:[
            {id:"display",title:qsTr("Display"),description:qsTr("Resolution, scaling and screen color."),items:[["kcm_kscreen",qsTr("Displays"),qsTr("Monitor arrangement and resolution")],["kcm_nightlight",qsTr("Night light"),qsTr("Comfortable screen color at night")]]},
            {id:"sound",title:qsTr("Sound"),description:qsTr("Audio devices and volume."),items:[["kcm_pulseaudio",qsTr("Audio"),qsTr("Input, output and application volume")],["kcm_soundtheme",qsTr("Sound theme"),qsTr("System sounds")]]},
            {id:"input",title:qsTr("Input devices"),description:qsTr("Keyboard, mouse and touchpad."),items:[["kcm_keyboard",qsTr("Keyboard"),qsTr("Layouts and repeat rate")],["kcm_mouse",qsTr("Mouse"),qsTr("Pointer behavior")],["kcm_touchpad",qsTr("Touchpad"),qsTr("Scrolling and gestures")],["kcm_keys",qsTr("Shortcuts"),qsTr("Keyboard shortcuts")],["kcm_gamecontroller",qsTr("Game controllers"),qsTr("Test connected controllers")]]},
            {id:"network",title:qsTr("Network"),description:qsTr("Manage your connections."),items:[["kcm_networkmanagement",qsTr("Connections"),qsTr("Wi-Fi, wired and VPN profiles")],["kcm_mobile_hotspot",qsTr("Hotspot"),qsTr("Share a network connection")],["kcm_bluetooth",qsTr("Bluetooth"),qsTr("Pair and manage devices")]]},
            {id:"storage",title:qsTr("Storage"),description:qsTr("Connected drives and personal folders."),items:[["kcm_device_automounter",qsTr("Removable devices"),qsTr("Automatic mounting")],["kcm_desktoppaths",qsTr("Personal folders"),qsTr("Default file locations")]]}]},
        {title:qsTr("System"),entries:[
            {id:"users",title:qsTr("Users"),description:qsTr("Manage user accounts."),items:[["kcm_users",qsTr("User accounts"),qsTr("Account details and permissions")]]},
            {id:"notifications",title:qsTr("Notifications"),description:qsTr("Choose when the desktop interrupts you."),items:[["kcm_notifications",qsTr("Notification behavior"),qsTr("Application alerts and actions")]]},
            {id:"time",title:qsTr("Date & time"),description:qsTr("System clock and time zone."),items:[["kcm_clock",qsTr("Date and time"),qsTr("Time zone and clock synchronization")]]},
            {id:"language",title:qsTr("Language & region"),description:qsTr("Language and regional formats."),items:[["kcm_regionandlang",qsTr("Language and formats"),qsTr("Locale, numbers and dates")]]},
            {id:"access",title:qsTr("Accessibility"),description:qsTr("Make the computer easier to use."),items:[["kcm_access",qsTr("Accessibility"),qsTr("Keyboard and visual assistance")]]},
            {id:"apps",title:qsTr("Applications"),description:qsTr("Default applications and startup."),items:[["kcm_componentchooser",qsTr("Default applications"),qsTr("Browser, file manager and other defaults")],["kcm_filetypes",qsTr("File associations"),qsTr("Choose how files open")],["kcm_autostart",qsTr("Autostart"),qsTr("Applications launched on sign-in")]]},
            {id:"power",title:qsTr("Power & session"),description:qsTr("Energy and session preferences."),items:[["kcm_powerdevilprofilesconfig",qsTr("Power management"),qsTr("Sleep and energy profiles")],["kcm_smserver",qsTr("Desktop session"),qsTr("Login and logout behavior")]]},
            {id:"extensions",title:qsTr("Lunara extensions"),description:qsTr("Optional modules managed by lpkg."),items:[]},
            {id:"about",title:qsTr("About"),description:qsTr("Your computer, at a glance."),items:[]}]}
    ]
    readonly property var allPages: groups.reduce((pages, group) => pages.concat(group.entries), [])
    readonly property var current: allPages.find(p=>p.id===page) || allPages[0]
    function matches(p) {
        const q=query.trim().toLowerCase()
        return !q || (p.title+" "+p.description+" "+p.items.map(i=>i[1]+" "+i[2]).join(" ")).toLowerCase().includes(q)
    }
    function selectPage(id) {
        page=id
        if (contentScroll.contentItem) contentScroll.contentItem.contentY=0
    }

    component NavEntry: ItemDelegate {
        id:nav
        required property var modelData
        Layout.fillWidth:true
        visible:window.matches(modelData)
        implicitHeight:34
        leftPadding:10
        rightPadding:8
        topPadding:4
        bottomPadding:4
        highlighted:window.page===modelData.id
        hoverEnabled:true
        onClicked:window.selectPage(modelData.id)
        Accessible.name:modelData.title
        background:Rectangle {
            radius:8
            color:nav.highlighted ? L.Theme.selectedSurface : nav.hovered ? L.Theme.hoverSurface : "transparent"
            border.width:nav.visualFocus ? 1 : 0
            border.color:L.Theme.accent
            Behavior on color { ColorAnimation { duration:120 } }
            Rectangle {
                anchors.left:parent.left
                anchors.leftMargin:1
                anchors.verticalCenter:parent.verticalCenter
                width:3
                height:19
                radius:2
                color:L.Theme.accent
                visible:nav.highlighted
            }
        }
        contentItem:RowLayout {
            spacing:10
            Rectangle {
                Layout.preferredWidth:24
                Layout.preferredHeight:24
                radius:6
                color:L.Theme.dark ? "transparent" : L.Theme.iconSurface
                Image { anchors.centerIn:parent; width:17; height:17; source:"qrc:/assets/"+nav.modelData.id+".svg"; sourceSize.width:20; sourceSize.height:20 }
            }
            Label { Layout.fillWidth:true; text:nav.modelData.title; color:L.Theme.text; font.pixelSize:L.Theme.bodySize; font.weight:nav.highlighted ? Font.Medium : Font.Normal; elide:Text.ElideRight }
        }
    }

    component GroupTitle: Label {
        color:L.Theme.secondaryText
        font.pixelSize:L.Theme.captionSize
        font.weight:Font.DemiBold
        topPadding:10
        bottomPadding:3
    }
    component InfoCell: ColumnLayout {
        property string label
        property string value
        spacing:6
        Label { Layout.fillWidth:true; text:parent.label; color:L.Theme.secondaryText; font.pixelSize:L.Theme.captionSize; wrapMode:Text.WordWrap }
        Label { Layout.fillWidth:true; text:parent.value; color:L.Theme.text; wrapMode:Text.Wrap; font.pixelSize:L.Theme.subtitleSize; font.weight:Font.Medium }
    }
    component InfoTile: L.Card {
        id: tile
        property string label
        property string value
        property string iconName
        Layout.fillWidth:true
        Layout.fillHeight:true
        Layout.preferredWidth:0
        Layout.minimumHeight:106
        padding:18
        glass:true
        ColumnLayout {
            width:parent.width
            spacing:8
            RowLayout {
                Layout.fillWidth:true
                spacing:8
                Rectangle {
                    Layout.preferredWidth:24
                    Layout.preferredHeight:24
                    radius:5
                    color:L.Theme.dark ? "transparent" : L.Theme.iconSurface
                    Image {
                        anchors.centerIn:parent
                        width:17; height:17
                        source:"qrc:/assets/"+tile.iconName+".svg"
                        sourceSize.width:24; sourceSize.height:24
                    }
                }
                Label {
                    Layout.fillWidth:true
                    text:tile.label
                    color:L.Theme.secondaryText
                    font.pixelSize:L.Theme.captionSize
                    wrapMode:Text.WordWrap
                }
            }
            Label {
                Layout.fillWidth:true
                text:tile.value
                color:L.Theme.text
                font.pixelSize:L.Theme.sectionSize
                font.weight:Font.Medium
                wrapMode:Text.Wrap
            }
        }
    }
    component ThinLine: Rectangle {
        Layout.fillWidth:true
        implicitHeight:1
        color:L.Theme.border
        opacity:0.65
    }
    component ModuleRow: L.SettingRow {
        id: moduleRow
        property string moduleId
        readonly property bool available: settingsBackend.modules.includes(moduleId)
        accessory:L.ActionButton {
            text:moduleRow.available ? qsTr("Configure  ›") : qsTr("Unavailable")
            enabled:moduleRow.available && !settingsBackend.loading
            onClicked:settingsBackend.openModule(moduleRow.moduleId)
            Accessible.name:qsTr("Configure %1").arg(moduleRow.title)
        }
    }
    RowLayout {
        anchors.fill:parent
        anchors.margins:12
        spacing:12
        Item {
            Layout.fillHeight:true
            Layout.preferredWidth:226
            Layout.minimumWidth:206
            Rectangle {
                anchors.fill:parent
                anchors.topMargin:3
                anchors.bottomMargin:-3
                radius:L.Theme.radius + 1
                color:L.Theme.shadowNear
            }
            Rectangle {
                anchors.fill:parent
                radius:L.Theme.radius
                color:L.Theme.sidebar
                border.color:L.Theme.glassBorder
            }
            ColumnLayout {
                anchors.fill:parent
                anchors.margins:12
                spacing:12
                RowLayout {
                    Layout.fillWidth:true
                    Image { source:"qrc:/assets/logo.svg"; sourceSize.width:32; sourceSize.height:32; Layout.preferredWidth:32; Layout.preferredHeight:32 }
                    Label { text:qsTr("Settings"); font.pixelSize:22; font.weight:Font.DemiBold; color:L.Theme.text }
                }
                L.InputField {
                    Layout.fillWidth:true
                    placeholderText:qsTr("Search settings…")
                    onTextChanged:window.query=text
                    Accessible.name:qsTr("Search settings")
                }
                ScrollView {
                    id:navScroll
                    Layout.fillWidth:true
                    Layout.fillHeight:true
                    clip:true
                    contentWidth:availableWidth
                    ScrollBar.horizontal.policy:ScrollBar.AlwaysOff
                    ColumnLayout {
                        width:navScroll.availableWidth
                        spacing:2
                        Repeater {
                            model:window.groups
                            ColumnLayout {
                                required property var modelData
                                Layout.fillWidth:true
                                spacing:3
                                visible:modelData.entries.some(p=>p.id!=="about" && window.matches(p))
                                GroupTitle { text:modelData.title }
                                Repeater {
                                    model:modelData.entries.filter(p=>p.id!=="about")
                                    NavEntry {}
                                }
                            }
                        }
                        Label { Layout.fillWidth:true; visible:!window.allPages.some(p=>window.matches(p)); text:qsTr("No matching settings"); color:L.Theme.secondaryText; wrapMode:Text.WordWrap }
                    }
                }
                Rectangle { Layout.fillWidth:true; implicitHeight:1; color:L.Theme.border; visible:aboutEntry.visible }
                NavEntry {
                    id:aboutEntry
                    modelData:window.allPages.find(p=>p.id==="about")
                }
                Label { text:"Lunara Linux"; color:L.Theme.secondaryText; font.pixelSize:11 }
            }
        }
        ScrollView {
            id:contentScroll
            Layout.fillWidth:true
            Layout.fillHeight:true
            clip:true
            contentWidth:availableWidth
            ScrollBar.horizontal.policy:ScrollBar.AlwaysOff
            ColumnLayout {
                x:16
                y:14
                width:Math.max(0, contentScroll.availableWidth-32)
                spacing:14
                L.SectionHeading { Layout.fillWidth:true; title:window.current.title; description:window.current.description }
                L.Card {
                    glass:true
                    Layout.fillWidth:true
                    visible:window.page==="appearance"
                    ColumnLayout {
                        width:parent.width
                        spacing:14
                        Label { text:qsTr("System colors"); color:L.Theme.text; font.pixelSize:L.Theme.sectionSize; font.weight:Font.DemiBold }
                        GridLayout {
                            Layout.fillWidth:true
                            columns:width>=420 ? 3 : 1
                            columnSpacing:12
                            rowSpacing:12
                            Repeater {
                                model:[{id:"LunaraDark",name:"Lunara",bg:"#171b27",surface:"#303b58",fg:"#eef2ff",accent:"#adbaff"},{id:"BreezeLight",name:qsTr("Light"),bg:"#eff0f1",surface:"#fff",fg:"#232629",accent:"#3daee9"},{id:"BreezeDark",name:qsTr("Dark"),bg:"#232629",surface:"#35393e",fg:"#eff0f1",accent:"#3daee9"}]
                                ItemDelegate {
                                    id:schemeCard
                                    required property var modelData
                                    Layout.fillWidth:true
                                    Layout.preferredWidth:0
                                    implicitHeight:108
                                    enabled:settingsBackend.schemes.includes(modelData.id)&&!settingsBackend.applying
                                    highlighted:settingsBackend.currentScheme===modelData.id
                                    Accessible.name:qsTr("Apply %1 system colors").arg(modelData.name)
                                    onClicked:settingsBackend.applyScheme(modelData.id)
                                    background:Rectangle { radius:10; color:L.Theme.glassField; border.width:schemeCard.visualFocus||schemeCard.highlighted?2:1; border.color:schemeCard.visualFocus||schemeCard.highlighted?L.Theme.accent:schemeCard.hovered?L.Theme.selectedBorder:L.Theme.glassBorder }
                                    contentItem:ColumnLayout {
                                        spacing:6
                                        Rectangle {
                                            Layout.fillWidth:true
                                            Layout.preferredHeight:66
                                            radius:6
                                            color:schemeCard.modelData.bg
                                            border.color:L.Theme.border
                                            Rectangle {
                                                anchors.centerIn:parent
                                                width:parent.width*.76
                                                height:parent.height*.68
                                                radius:4
                                                color:schemeCard.modelData.surface
                                                Rectangle { x:7; y:8; width:parent.width*.66; height:4; radius:2; color:schemeCard.modelData.fg; opacity:.8 }
                                                Rectangle { x:7; y:19; width:parent.width*.45; height:3; radius:1; color:schemeCard.modelData.fg; opacity:.45 }
                                                Rectangle { anchors.right:parent.right; anchors.bottom:parent.bottom; anchors.margins:6; width:26; height:10; radius:3; color:schemeCard.modelData.accent }
                                            }
                                        }
                                        Label { Layout.fillWidth:true; text:schemeCard.modelData.name; horizontalAlignment:Text.AlignHCenter; color:L.Theme.text }
                                    }
                                }
                            }
                        }
                        Label { Layout.fillWidth:true; visible:settingsBackend.appearanceError.length>0; text:settingsBackend.appearanceError; color:L.Theme.secondaryText; wrapMode:Text.WordWrap }
                        Label { Layout.fillWidth:true; text:settingsBackend.applying?qsTr("Applying system colors…"):qsTr("Applies to the desktop and palette-aware applications."); color:L.Theme.secondaryText; wrapMode:Text.WordWrap }
                    }
                }
                L.Card {
                    glass:true
                    Layout.fillWidth:true
                    visible:window.page==="about"
                    padding:24
                    RowLayout {
                        width:parent.width
                        spacing:20
                        Image { Layout.preferredWidth:76; Layout.preferredHeight:76; source:"qrc:/assets/logo.svg"; sourceSize.width:112; sourceSize.height:112 }
                        ColumnLayout {
                            Layout.fillWidth:true
                            spacing:6
                            Label { Layout.fillWidth:true; text:"Lunara Linux"; font.pixelSize:L.Theme.displaySize; font.weight:Font.DemiBold; color:L.Theme.text; wrapMode:Text.WordWrap }
                            Label { Layout.fillWidth:true; text:qsTr("Desktop development preview"); color:L.Theme.secondaryText; font.pixelSize:L.Theme.bodySize; wrapMode:Text.WordWrap }
                            Label { text:qsTr("DEVELOPMENT"); color:L.Theme.accent; font.pixelSize:L.Theme.captionSize; font.weight:Font.DemiBold }
                        }
                    }
                }
                L.Card {
                    glass:true
                    Layout.fillWidth:true
                    visible:window.page==="about"
                    padding:18
                    ColumnLayout {
                        width:parent.width
                        spacing:12
                        InfoCell { Layout.fillWidth:true; label:qsTr("Device name"); value:settingsBackend.deviceName }
                        ThinLine {}
                        InfoCell { Layout.fillWidth:true; label:qsTr("Base operating system"); value:settingsBackend.operatingSystem }
                    }
                }
                Label {
                    Layout.fillWidth:true
                    visible:window.page==="about"
                    text:qsTr("Device specifications")
                    font.pixelSize:L.Theme.sectionSize
                    font.weight:Font.DemiBold
                    color:L.Theme.text
                }
                GridLayout {
                    Layout.fillWidth:true
                    visible:window.page==="about"
                    columns:width>=690 ? 3 : width>=400 ? 2 : 1
                    columnSpacing:12
                    rowSpacing:12
                    InfoTile { label:qsTr("Processor"); value:settingsBackend.processor; iconName:"about" }
                    InfoTile { label:qsTr("Memory"); value:settingsBackend.ram; iconName:"storage" }
                    InfoTile { label:qsTr("System filesystem"); value:settingsBackend.storage; iconName:"storage" }
                    InfoTile { label:qsTr("Kernel"); value:settingsBackend.kernel; iconName:"about" }
                    InfoTile { label:qsTr("Architecture"); value:settingsBackend.architecture; iconName:"workspace" }
                    InfoTile { label:qsTr("Graphics session"); value:settingsBackend.sessionType; iconName:"display" }
                }
                L.Card {
                    glass:true
                    Layout.fillWidth:true
                    visible:window.current.items.length>0
                    ColumnLayout {
                        width:parent.width
                        spacing:10
                        Label { text:window.page==="appearance"?qsTr("More appearance options"):qsTr("Configuration"); color:L.Theme.text; font.pixelSize:L.Theme.sectionSize; font.weight:Font.DemiBold }
                        Repeater {
                            model:window.current.items
                            ColumnLayout {
                                required property var modelData
                                required property int index
                                Layout.fillWidth:true
                                ThinLine { visible:parent.index>0 }
                                ModuleRow { Layout.fillWidth:true; moduleId:modelData[0]; title:modelData[1]; description:modelData[2] }
                            }
                        }
                    }
                }
                ColumnLayout {
                    visible: window.page === "extensions"
                    Layout.fillWidth: true
                    Label {
                        visible: settingsBackend.extensions.length === 0
                        text: qsTr("No installed extensions expose a Settings card.")
                        color: L.Theme.secondaryText
                        wrapMode: Text.WordWrap
                        Layout.fillWidth: true
                    }
                    Repeater {
                        model: settingsBackend.extensions
                        L.Card {
                            required property var modelData
                            Layout.fillWidth: true
                            ColumnLayout {
                                width: parent.width
                                Label {
                                    Layout.fillWidth: true
                                    text: modelData.title
                                    textFormat: Text.PlainText
                                    wrapMode: Text.Wrap
                                    color: L.Theme.text
                                    font.weight: Font.DemiBold
                                }
                                Label {
                                    Layout.fillWidth: true
                                    text: modelData.description
                                    textFormat: Text.PlainText
                                    wrapMode: Text.Wrap
                                    color: L.Theme.secondaryText
                                }
                                Label {
                                    Layout.fillWidth: true
                                    text: modelData.id + " " + modelData.version
                                    textFormat: Text.PlainText
                                    wrapMode: Text.Wrap
                                    color: L.Theme.secondaryText
                                }
                            }
                        }
                    }
                    L.ActionButton { text: qsTr("Refresh"); onClicked: settingsBackend.refresh() }
                }
                Label { Layout.fillWidth:true; visible:window.page!=="about" && window.page!=="extensions" && settingsBackend.error.length>0; text:settingsBackend.error; color:L.Theme.secondaryText; wrapMode:Text.WordWrap }
                RowLayout {
                    visible:window.page!=="about" && window.page!=="extensions"
                    Label { text:settingsBackend.loading?qsTr("Discovering installed modules…"):qsTr("Advanced controls use installed KDE modules."); color:L.Theme.secondaryText; Layout.fillWidth:true; wrapMode:Text.WordWrap }
                    L.ActionButton { text:qsTr("Refresh"); enabled:!settingsBackend.loading; onClicked:settingsBackend.refresh() }
                }
                Item { Layout.preferredHeight:20 }
            }
        }
    }
}
