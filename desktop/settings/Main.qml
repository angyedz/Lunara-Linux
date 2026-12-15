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
    readonly property var currentGroup: groups.find(g=>g.entries.some(p=>p.id===current.id))

    Shortcut {
        sequence: StandardKey.Find
        onActivated: {
            searchField.forceActiveFocus()
            searchField.selectAll()
        }
    }
    function matches(p) {
        const q=query.trim().toLowerCase()
        return !q || (p.title+" "+p.description+" "+p.items.map(i=>i[1]+" "+i[2]).join(" ")).toLowerCase().includes(q)
    }
    function selectPage(id) {
        page=id
        if (contentScroll.contentItem) contentScroll.contentItem.contentY=0
    }
    function revealFocus(view, item) {
        const flick=view.contentItem
        if (!flick || !flick.contentItem || view.height<=0) return
        const y=item.mapToItem(flick.contentItem,0,0).y
        if (y<flick.contentY)
            flick.contentY=Math.max(0,y-4)
        else if (y+item.height>flick.contentY+view.height)
            flick.contentY=Math.min(Math.max(0,view.contentHeight-view.height),y+item.height-view.height+4)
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
        focusPolicy:Qt.StrongFocus
        onClicked:window.selectPage(modelData.id)
        onVisualFocusChanged:if (visualFocus && modelData.id!=="about") window.revealFocus(navScroll,nav)
        Accessible.name:modelData.title
        background:Rectangle {
            radius:8
            color:nav.highlighted ? L.Theme.selectedSurface : nav.hovered ? L.Theme.hoverSurface : "transparent"
            border.width:nav.visualFocus ? 2 : 0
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
    component PageHeading: ColumnLayout {
        Layout.fillWidth:true
        spacing:7
        Label {
            Layout.fillWidth:true
            text:window.currentGroup.title
            color:L.Theme.accent
            font.pixelSize:L.Theme.captionSize
            font.weight:Font.DemiBold
            wrapMode:Text.Wrap
        }
        Label {
            Layout.fillWidth:true
            text:window.current.title
            color:L.Theme.text
            font.pixelSize:36
            font.weight:Font.DemiBold
            wrapMode:Text.Wrap
            Accessible.role:Accessible.Heading
        }
        Label {
            Layout.fillWidth:true
            text:window.current.description
            color:L.Theme.secondaryText
            font.pixelSize:L.Theme.bodySize
            wrapMode:Text.WordWrap
        }
    }
    component ModuleRow: ItemDelegate {
        id: moduleRow
        property string moduleId
        property string title
        property string description
        readonly property bool available: settingsBackend.modules.includes(moduleId)
        Layout.fillWidth:true
        spacing:14
        padding:12
        implicitHeight:Math.max(58, implicitContentHeight+topPadding+bottomPadding)
        enabled:available && !settingsBackend.loading
        hoverEnabled:true
        focusPolicy:Qt.StrongFocus
        Accessible.name:title
        Accessible.description:available ? description : qsTr("%1. Not available on this system.").arg(description)
        onClicked:settingsBackend.openModule(moduleId)
        onVisualFocusChanged:if (visualFocus) window.revealFocus(contentScroll,moduleRow)
        background:Rectangle {
            radius:7
            color:moduleRow.down ? L.Theme.selectedSurface : moduleRow.hovered ? L.Theme.hoverSurface : "transparent"
            border.width:moduleRow.visualFocus ? 2 : 0
            border.color:L.Theme.accent
        }
        contentItem:RowLayout {
            spacing:16
            ColumnLayout {
                Layout.fillWidth:true
                Layout.minimumWidth:0
                spacing:3
                Label {
                    Layout.fillWidth:true
                    color:L.Theme.text
                    text:moduleRow.title
                    font.pixelSize:L.Theme.bodySize
                    font.weight:Font.DemiBold
                    wrapMode:Text.Wrap
                }
                Label {
                    Layout.fillWidth:true
                    color:L.Theme.secondaryText
                    text:moduleRow.description
                    font.pixelSize:L.Theme.captionSize
                    wrapMode:Text.WordWrap
                }
            }
            Label {
                visible:!moduleRow.available
                text:settingsBackend.loading ? qsTr("Checking…") : qsTr("Unavailable")
                color:L.Theme.secondaryText
                font.pixelSize:L.Theme.captionSize
                Layout.maximumWidth:110
                horizontalAlignment:Text.AlignRight
                wrapMode:Text.Wrap
            }
            ShapeArrow {
                visible:moduleRow.available
                LayoutMirroring.enabled:Qt.application.layoutDirection===Qt.RightToLeft
            }
        }
    }
    component ShapeArrow: Item {
        implicitWidth:14
        implicitHeight:14
        Canvas {
            anchors.fill:parent
            scale:parent.LayoutMirroring.enabled ? -1 : 1
            readonly property color ink:L.Theme.secondaryText
            onInkChanged:requestPaint()
            onPaint: {
                const ctx=getContext("2d")
                ctx.clearRect(0,0,width,height)
                ctx.beginPath()
                ctx.moveTo(5,3)
                ctx.lineTo(9,7)
                ctx.lineTo(5,11)
                ctx.strokeStyle=ink
                ctx.lineWidth=1.5
                ctx.lineCap="round"
                ctx.lineJoin="round"
                ctx.stroke()
            }
        }
    }
    RowLayout {
        anchors.fill:parent
        spacing:0
        Rectangle {
            Layout.fillHeight:true
            Layout.preferredWidth:window.width<880 ? 214 : 236
            color:L.Theme.sidebar
            ColumnLayout {
                anchors.fill:parent
                anchors.margins:16
                spacing:12
                RowLayout {
                    Layout.fillWidth:true
                    Layout.topMargin:3
                    Layout.bottomMargin:4
                    spacing:10
                    Image { source:"qrc:/assets/logo.svg"; sourceSize.width:32; sourceSize.height:32; Layout.preferredWidth:32; Layout.preferredHeight:32 }
                    Label { Layout.fillWidth:true; text:qsTr("Settings"); font.pixelSize:21; font.weight:Font.DemiBold; color:L.Theme.text; elide:Text.ElideRight }
                }
                L.InputField {
                    id:searchField
                    Layout.fillWidth:true
                    leftPadding:34
                    placeholderText:qsTr("Search settings…")
                    onTextChanged:window.query=text
                    onAccepted: {
                        const result=window.allPages.find(p=>window.matches(p))
                        if (text.trim() && result) window.selectPage(result.id)
                    }
                    Keys.onEscapePressed:clear()
                    Accessible.name:qsTr("Search settings")
                    Item {
                        anchors.left:parent.left
                        anchors.leftMargin:12
                        anchors.verticalCenter:parent.verticalCenter
                        width:14
                        height:14
                        Rectangle {
                            width:9; height:9; radius:5
                            color:"transparent"
                            border.color:L.Theme.secondaryText
                            border.width:1
                        }
                        Rectangle {
                            x:8; y:8; width:6; height:1
                            transformOrigin:Item.Left
                            rotation:45
                            color:L.Theme.secondaryText
                        }
                    }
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
            }
        }
        Rectangle { Layout.fillHeight:true; Layout.preferredWidth:1; color:L.Theme.border }
        ScrollView {
            id:contentScroll
            Layout.fillWidth:true
            Layout.fillHeight:true
            clip:true
            contentWidth:availableWidth
            contentHeight:mainColumn.implicitHeight+2*mainColumn.y
            ScrollBar.horizontal.policy:ScrollBar.AlwaysOff
            ColumnLayout {
                id:mainColumn
                x:(contentScroll.availableWidth-width)/2
                y:window.height<620 ? 20 : 32
                width:Math.max(0, Math.min(865,contentScroll.availableWidth-(window.width<880 ? 40 : 64)))
                spacing:20
                PageHeading {}
                L.Card {
                    Layout.fillWidth:true
                    visible:window.page==="appearance"
                    padding:16
                    ColumnLayout {
                        width:parent.width
                        spacing:12
                        ColumnLayout {
                            Layout.fillWidth:true
                            spacing:3
                            Label { Layout.fillWidth:true; text:qsTr("System colors"); color:L.Theme.text; font.pixelSize:L.Theme.sectionSize; font.weight:Font.DemiBold; wrapMode:Text.Wrap }
                            Label {
                                Layout.fillWidth:true
                                text:settingsBackend.applying ? qsTr("Applying system colors…") : qsTr("Changes the desktop and applications that follow the system palette.")
                                color:L.Theme.secondaryText
                                font.pixelSize:L.Theme.captionSize
                                wrapMode:Text.WordWrap
                            }
                        }
                        GridLayout {
                            Layout.fillWidth:true
                            columns:width>=420 ? 3 : width>=275 ? 2 : 1
                            columnSpacing:10
                            rowSpacing:10
                            Repeater {
                                model:[
                                    {id:"LunaraDark",name:qsTr("Lunara Dark"),bg:"#171b27",surface:"#222838",fg:"#eef2ff",accent:"#adbaff"},
                                    {id:"LunaraLight",name:qsTr("Lunara Light"),bg:"#f3f5f8",surface:"#ffffff",fg:"#19212d",accent:"#245fa7"},
                                    {id:"BreezeLight",name:qsTr("Breeze Light"),bg:"#eff0f1",surface:"#ffffff",fg:"#232629",accent:"#3daee9"},
                                    {id:"BreezeDark",name:qsTr("Breeze Dark"),bg:"#232629",surface:"#31363b",fg:"#eff0f1",accent:"#3daee9"}]
                                ItemDelegate {
                                    id:schemeCard
                                    required property var modelData
                                    readonly property color previewInk:modelData.fg
                                    Layout.fillWidth:true
                                    Layout.preferredWidth:0
                                    padding:7
                                    implicitHeight:implicitContentHeight+topPadding+bottomPadding
                                    enabled:settingsBackend.schemes.includes(modelData.id) && !settingsBackend.applying
                                    highlighted:settingsBackend.currentScheme===modelData.id
                                    hoverEnabled:true
                                    focusPolicy:Qt.StrongFocus
                                    Accessible.name:qsTr("Apply %1 system colors").arg(modelData.name)
                                    Accessible.description:highlighted ? qsTr("Current system colors") : ""
                                    onClicked:settingsBackend.applyScheme(modelData.id)
                                    onVisualFocusChanged:if (visualFocus) window.revealFocus(contentScroll,schemeCard)
                                    background:Rectangle {
                                        radius:8
                                        color:schemeCard.down ? L.Theme.hoverSurface : schemeCard.highlighted ? L.Theme.selectedSurface : L.Theme.field
                                        border.width:schemeCard.visualFocus ? 2 : 1
                                        border.color:schemeCard.visualFocus || schemeCard.highlighted ? L.Theme.accent : schemeCard.hovered ? L.Theme.selectedBorder : L.Theme.border
                                    }
                                    contentItem:ColumnLayout {
                                        spacing:6
                                        Rectangle {
                                            Layout.fillWidth:true
                                            Layout.preferredHeight:59
                                            radius:5
                                            color:schemeCard.modelData.bg
                                            border.color:Qt.rgba(schemeCard.previewInk.r,schemeCard.previewInk.g,schemeCard.previewInk.b,0.12)
                                            Rectangle {
                                                anchors.centerIn:parent
                                                width:parent.width*0.73
                                                height:39
                                                radius:4
                                                color:schemeCard.modelData.surface
                                                border.color:Qt.rgba(schemeCard.previewInk.r,schemeCard.previewInk.g,schemeCard.previewInk.b,0.16)
                                                Rectangle {
                                                    x:7; y:7; width:parent.width-14; height:1
                                                    color:schemeCard.modelData.fg
                                                    opacity:0.22
                                                }
                                                Rectangle { x:7; y:15; width:parent.width*0.52; height:3; radius:1; color:schemeCard.modelData.fg; opacity:0.82 }
                                                Rectangle { x:7; y:23; width:parent.width*0.32; height:2; radius:1; color:schemeCard.modelData.fg; opacity:0.40 }
                                                Rectangle { anchors.right:parent.right; anchors.bottom:parent.bottom; anchors.margins:5; width:parent.width*0.23; height:7; radius:2; color:schemeCard.modelData.accent }
                                            }
                                        }
                                        RowLayout {
                                            Layout.fillWidth:true
                                            Layout.leftMargin:3
                                            Layout.rightMargin:3
                                            Label {
                                                Layout.fillWidth:true
                                                text:schemeCard.modelData.name
                                                color:L.Theme.text
                                                font.pixelSize:L.Theme.captionSize
                                                font.weight:schemeCard.highlighted ? Font.DemiBold : Font.Normal
                                                elide:Text.ElideRight
                                            }
                                            Rectangle {
                                                visible:schemeCard.highlighted
                                                Layout.preferredWidth:8
                                                Layout.preferredHeight:8
                                                radius:4
                                                color:L.Theme.accent
                                            }
                                        }
                                    }
                                }
                            }
                        }
                        Label { Layout.fillWidth:true; visible:settingsBackend.appearanceError.length>0; text:settingsBackend.appearanceError; color:L.Theme.secondaryText; wrapMode:Text.WordWrap }
                    }
                }
                L.Card {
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
                ColumnLayout {
                    Layout.fillWidth:true
                    visible:window.current.items.length>0
                    spacing:9
                    Label {
                        Layout.fillWidth:true
                        text:window.page==="appearance" ? qsTr("Desktop appearance") : qsTr("Configuration")
                        color:L.Theme.text
                        font.pixelSize:L.Theme.sectionSize
                        font.weight:Font.DemiBold
                        wrapMode:Text.Wrap
                    }
                    L.Card {
                        Layout.fillWidth:true
                        padding:4
                        ColumnLayout {
                            width:parent.width
                            spacing:0
                            Repeater {
                                model:window.current.items
                                ColumnLayout {
                                    required property var modelData
                                    required property int index
                                    Layout.fillWidth:true
                                    spacing:0
                                    ThinLine { visible:parent.index>0; Layout.leftMargin:12; Layout.rightMargin:12 }
                                    ModuleRow { moduleId:modelData[0]; title:modelData[1]; description:modelData[2] }
                                }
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
