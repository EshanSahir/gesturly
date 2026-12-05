import QtQuick
import QtQuick.Controls.Basic
import "../styles"

Item {
    id: settings
    width: 1020
    height: 700

    Binding { target: Theme; property: "dark"; value: bridge.darkTheme }
    Binding { target: Theme; property: "mode"; value: bridge.themeMode }
    Binding { target: Theme; property: "accentName"; value: bridge.accent }

    property int tab: 0
    property var tabNames: ["Dashboard", "Gestures", "Apps", "Profiles",
                            "Calibration", "Appearance", "Settings", "About"]
    property var tabGlyphs: ["◫", "☝", "▦", "◉", "✛", "◐", "⚙", "ⓘ"]
    property var appModel: bridge.installedApps
    property string macroName: ""

    Rectangle {
        anchors.fill: parent
        color: Theme.panel
    }

    // ------------------------------------------------------------- sidebar
    Rectangle {
        id: sidebar
        width: 210
        anchors.left: parent.left
        anchors.top: parent.top
        anchors.bottom: parent.bottom
        color: Theme.glassDeep

        Row {
            x: 18
            y: 18
            spacing: 10

            Rectangle {
                width: 28
                height: 28
                radius: 9
                color: Theme.accentColor
                Text {
                    anchors.centerIn: parent
                    text: "G"
                    color: "#0c0f14"
                    font.family: Theme.fontFamily
                    font.pixelSize: 15
                    font.weight: Font.Bold
                }
            }
            Column {
                Text {
                    text: "Gesturly"
                    color: Theme.text
                    font.family: Theme.fontFamily
                    font.pixelSize: 14
                    font.weight: Font.DemiBold
                }
                Text {
                    text: "v" + bridge.version
                    color: Theme.muted
                    font.family: Theme.fontFamily
                    font.pixelSize: 9
                }
            }
        }

        Column {
            anchors.top: parent.top
            anchors.topMargin: 64
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.margins: 12
            spacing: 3

            Repeater {
                model: settings.tabNames
                delegate: Rectangle {
                    width: parent.width
                    height: 36
                    radius: 10
                    color: settings.tab === index ? Qt.rgba(1, 1, 1, 0.10) : "transparent"
                    border.width: settings.tab === index ? 1 : 0
                    border.color: Theme.rim

                    Row {
                        x: 12
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: 10
                        Text {
                            text: settings.tabGlyphs[index]
                            color: settings.tab === index ? Theme.accentColor : Theme.muted
                            font.family: Theme.fontFamily
                            font.pixelSize: 13
                            anchors.verticalCenter: parent.verticalCenter
                        }
                        Text {
                            text: modelData
                            color: settings.tab === index ? Theme.text : Theme.muted
                            font.family: Theme.fontFamily
                            font.pixelSize: 12
                            font.weight: settings.tab === index ? Font.DemiBold : Font.Normal
                            anchors.verticalCenter: parent.verticalCenter
                        }
                    }

                    MouseArea {
                        anchors.fill: parent
                        hoverEnabled: true
                        onClicked: settings.tab = index
                    }
                }
            }
        }

        Row {
            anchors.left: parent.left
            anchors.bottom: parent.bottom
            anchors.margins: 18
            spacing: 6
            Rectangle {
                width: 7
                height: 7
                radius: 4
                color: Theme.modeColor(bridge.stateName)
                anchors.verticalCenter: parent.verticalCenter
            }
            Text {
                text: bridge.stateTitle
                color: Theme.muted
                font.family: Theme.fontFamily
                font.pixelSize: 10
                anchors.verticalCenter: parent.verticalCenter
            }
        }
    }

    // --------------------------------------------------------- titlebar
    Rectangle {
        id: titlebar
        anchors.left: sidebar.right
        anchors.right: parent.right
        anchors.top: parent.top
        height: 46
        color: "transparent"

        Text {
            x: 22
            anchors.verticalCenter: parent.verticalCenter
            text: settings.tabNames[settings.tab]
            color: Theme.text
            font.family: Theme.fontFamily
            font.pixelSize: 14
            font.weight: Font.DemiBold
        }

        MouseArea {
            anchors.fill: parent
            anchors.rightMargin: 100
            onPressed: bridge.triggerAction("window_drag", null)
        }

        Row {
            anchors.right: parent.right
            anchors.rightMargin: 14
            anchors.verticalCenter: parent.verticalCenter
            spacing: 8

            Repeater {
                model: [{ glyph: "–", action: "window_minimize" },
                        { glyph: "✕", action: "window_close" }]
                delegate: Rectangle {
                    width: 28
                    height: 28
                    radius: 9
                    color: Qt.rgba(1, 1, 1, 0.05)
                    border.width: 1
                    border.color: Theme.rim
                    Text {
                        anchors.centerIn: parent
                        text: modelData.glyph
                        color: Theme.muted
                        font.family: Theme.fontFamily
                        font.pixelSize: 12
                    }
                    MouseArea {
                        anchors.fill: parent
                        onClicked: bridge.triggerAction(modelData.action, null)
                    }
                }
            }
        }
    }

    // ---------------------------------------------------------- content
    ScrollView {
        id: scroller
        anchors.left: sidebar.right
        anchors.right: parent.right
        anchors.top: titlebar.bottom
        anchors.bottom: parent.bottom
        anchors.margins: 20
        clip: true
        contentWidth: availableWidth
        ScrollBar.vertical.policy: ScrollBar.AsNeeded

        Loader {
            width: scroller.availableWidth
            sourceComponent: {
                switch (settings.tab) {
                case 1: return gesturesTab
                case 2: return appsTab
                case 3: return profilesTab
                case 4: return calibrationTab
                case 5: return appearanceTab
                case 6: return settingsTab
                case 7: return aboutTab
                }
                return dashboardTab
            }
        }
    }

    // -------------------------------------------------------- dashboard
    Component {
        id: dashboardTab
        Column {
            spacing: 14

            Row {
                spacing: 14

                Repeater {
                    model: [
                        { label: "State", value: bridge.stateTitle,
                          note: bridge.handPresent ? "hand in view" : "no hand" },
                        { label: "Gestures", value: String(bridge.gestureCount),
                          note: "this session" },
                        { label: "Profile", value: bridge.activeProfile,
                          note: bridge.dominantHand + " handed" },
                        { label: "Models", value: bridge.modelsReady ? "Ready" : "Missing",
                          note: "hand + face" }
                    ]
                    delegate: Rectangle {
                        width: (scroller.availableWidth - 42) / 4
                        height: 84
                        radius: 16
                        color: Theme.dark ? Qt.rgba(1, 1, 1, 0.04) : Qt.rgba(0, 0, 0, 0.03)
                        border.width: 1
                        border.color: Theme.rim

                        Column {
                            x: 14
                            y: 14
                            spacing: 3
                            Text {
                                text: modelData.label
                                color: Theme.muted
                                font.family: Theme.fontFamily
                                font.pixelSize: 10
                            }
                            Text {
                                text: String(modelData.value)
                                color: Theme.text
                                font.family: Theme.fontFamily
                                font.pixelSize: 16
                                font.weight: Font.DemiBold
                            }
                            Text {
                                text: modelData.note
                                color: Theme.muted
                                font.family: Theme.fontFamily
                                font.pixelSize: 9
                            }
                        }
                    }
                }
            }

            SettingsCard {
                width: scroller.availableWidth
                title: "Quick switches"
                icon: "⚡"

                Row {
                    spacing: 8
                    Rectangle {
                        width: 118
                        height: 36
                        radius: 11
                        color: Theme.faint
                        border.width: 1
                        border.color: Theme.rim
                        Text {
                            anchors.centerIn: parent
                            text: bridge.stateName === "SLEEP" ? "Wake" : "Sleep"
                            color: Theme.text
                            font.family: Theme.fontFamily
                            font.pixelSize: 11
                        }
                        MouseArea {
                            anchors.fill: parent
                            onClicked: bridge.triggerAction(
                                bridge.stateName === "SLEEP" ? "wake" : "sleep", null)
                        }
                    }
                    Rectangle {
                        width: 118
                        height: 36
                        radius: 11
                        color: Theme.faint
                        border.width: 1
                        border.color: Theme.rim
                        Text {
                            anchors.centerIn: parent
                            text: bridge.listening ? "Stop dictation" : "Dictation"
                            color: Theme.text
                            font.family: Theme.fontFamily
                            font.pixelSize: 11
                        }
                        MouseArea {
                            anchors.fill: parent
                            onClicked: bridge.triggerAction("toggle_dictation", null)
                        }
                    }
                }

                ToggleRow {
                    width: parent.width
                    label: "Sounds"
                    description: "Short, quiet cues for every action"
                    checked: bridge.soundsEnabled
                    onToggled: bridge.submitSetting("sounds_enabled", value)
                }
                ToggleRow {
                    width: parent.width
                    label: "Tips"
                    description: "Occasional contextual hints"
                    checked: bridge.tipsEnabled
                    onToggled: bridge.submitSetting("tips_enabled", value)
                }
                ToggleRow {
                    width: parent.width
                    label: "Camera preview"
                    description: "Small live preview in the corner"
                    checked: bridge.cameraPreview
                    onToggled: bridge.submitSetting("camera_preview", value)
                }
                ToggleRow {
                    width: parent.width
                    label: "Debug overlay"
                    description: "Landmarks, FPS and gesture names"
                    checked: bridge.debugMode
                    onToggled: bridge.submitSetting("debug_mode", value)
                }
            }

            SettingsCard {
                width: scroller.availableWidth
                title: "Gesture history"
                subtitle: "Last 50 recognized gestures"
                icon: "☰"

                ListView {
                    width: parent.width
                    height: Math.min(300, Math.max(80, contentHeight))
                    clip: true
                    model: gestureHistory
                    spacing: 2

                    header: Row {
                        width: parent.width
                        spacing: 8
                        Repeater {
                            model: [["Time", 0.16], ["Gesture", 0.28], ["Action", 0.30],
                                    ["Confidence", 0.14], ["Hand", 0.10]]
                            delegate: Text {
                                width: parent ? parent.width * modelData[1] - 8 : 80
                                text: modelData[0]
                                color: Theme.muted
                                font.family: Theme.fontFamily
                                font.pixelSize: 9
                            }
                        }
                    }

                    delegate: Row {
                        width: parent.width
                        spacing: 8
                        Text {
                            width: parent.width * 0.16 - 8
                            text: model.time
                            color: Theme.muted
                            font.family: Theme.monoFamily
                            font.pixelSize: 10
                        }
                        Text {
                            width: parent.width * 0.28 - 8
                            text: model.gesture
                            color: Theme.text
                            font.family: Theme.fontFamily
                            font.pixelSize: 10
                            elide: Text.ElideRight
                        }
                        Text {
                            width: parent.width * 0.30 - 8
                            text: model.action
                            color: Theme.muted
                            font.family: Theme.fontFamily
                            font.pixelSize: 10
                            elide: Text.ElideRight
                        }
                        Text {
                            width: parent.width * 0.14 - 8
                            text: model.confidence
                            color: Theme.accentColor
                            font.family: Theme.fontFamily
                            font.pixelSize: 10
                        }
                        Text {
                            width: parent.width * 0.10 - 8
                            text: model.hand
                            color: Theme.muted
                            font.family: Theme.fontFamily
                            font.pixelSize: 10
                        }
                    }
                }
            }
        }
    }

    // --------------------------------------------------------- gestures
    Component {
        id: gesturesTab
        Column {
            spacing: 14

            SettingsCard {
                width: scroller.availableWidth
                title: "Built-in gestures"
                subtitle: "Priority is evaluated top to bottom; first match wins."
                icon: "☝"

                Repeater {
                    model: [
                        { name: "Timeout T", detail: "Both palms perpendicular, crossed — toggles Lock", cooldown: "1.2 s" },
                        { name: "Shrug", detail: "Both hands open, spread wide — cheat sheet", cooldown: "1.0 s" },
                        { name: "Dr. Manhattan", detail: "Index to forehead, still for 1 s — sleep", cooldown: "1.5 s" },
                        { name: "Ear double-tap", detail: "Index to the side of the head twice — dictation", cooldown: "1.5 s" },
                        { name: "App Wheel", detail: "Thumb, index, middle wide open — app launcher", cooldown: "0.8 s" },
                        { name: "Radial menu", detail: "Left fist still for 0.5 s", cooldown: "0.8 s" },
                        { name: "Four-finger swipe", detail: "Switch desktop / task view", cooldown: "0.7 s" },
                        { name: "Screenshot", detail: "Three-finger sideways swipe", cooldown: "1.0 s" },
                        { name: "Media", detail: "Thumb out — hold to play/pause, flick to skip", cooldown: "0.8 s" },
                        { name: "Click / right click", detail: "Pinch once; twice for right click", cooldown: "0.15 s" }
                    ]
                    delegate: Row {
                        width: parent.width
                        spacing: 10
                        Rectangle {
                            width: 6
                            height: 6
                            radius: 3
                            color: Theme.accentColor
                            anchors.verticalCenter: parent.verticalCenter
                        }
                        Column {
                            width: parent.width - 90
                            Text {
                                text: modelData.name
                                color: Theme.text
                                font.family: Theme.fontFamily
                                font.pixelSize: 11
                            }
                            Text {
                                text: modelData.detail
                                color: Theme.muted
                                font.family: Theme.fontFamily
                                font.pixelSize: 9
                                width: parent.width
                                wrapMode: Text.WordWrap
                            }
                        }
                        Text {
                            text: modelData.cooldown
                            color: Theme.muted
                            font.family: Theme.monoFamily
                            font.pixelSize: 9
                        }
                    }
                }
            }

            SettingsCard {
                width: scroller.availableWidth
                title: "Custom macros"
                subtitle: "Record a hand pose and assign an action."
                icon: "◈"

                Row {
                    spacing: 8
                    TextField {
                        id: macroNameField
                        width: 240
                        placeholderText: "Macro name"
                        text: settings.macroName
                        onTextChanged: settings.macroName = text
                    }
                    Rectangle {
                        width: 150
                        height: 36
                        radius: 11
                        color: bridge.macroRecording ? Qt.rgba(1, 0.42, 0.42, 0.85)
                                                    : Theme.accentColor
                        Text {
                            anchors.centerIn: parent
                            text: bridge.macroRecording ? "Recording…" : "Record macro"
                            color: "#0c0f14"
                            font.family: Theme.fontFamily
                            font.pixelSize: 11
                            font.weight: Font.DemiBold
                        }
                        MouseArea {
                            anchors.fill: parent
                            enabled: !bridge.macroRecording
                            onClicked: bridge.triggerAction("record_macro", {
                                name: settings.macroName || ("Macro " + (bridge.macros.length + 1))
                            })
                        }
                    }
                }

                Rectangle {
                    visible: bridge.macroRecording || bridge.macroConflict !== ""
                    width: parent.width
                    height: 26
                    radius: 8
                    color: Theme.faint
                    Rectangle {
                        width: parent.width * bridge.macroProgress
                        height: parent.height
                        radius: 8
                        color: Qt.rgba(0.38, 0.65, 0.98, 0.45)
                    }
                    Text {
                        anchors.centerIn: parent
                        text: bridge.macroConflict !== "" ? bridge.macroConflict
                                                          : "Hold the pose — 3 s"
                        color: Theme.text
                        font.family: Theme.fontFamily
                        font.pixelSize: 9
                    }
                }

                Repeater {
                    model: bridge.macros
                    delegate: Row {
                        width: parent.width
                        spacing: 8
                        Text {
                            width: parent.width - 96
                            text: (modelData.name || "Macro") + "  →  " + (modelData.action || "")
                            color: Theme.text
                            font.family: Theme.fontFamily
                            font.pixelSize: 10
                            elide: Text.ElideRight
                        }
                        Rectangle {
                            width: 76
                            height: 26
                            radius: 8
                            color: Theme.faint
                            border.width: 1
                            border.color: Theme.rim
                            Text {
                                anchors.centerIn: parent
                                text: "Remove"
                                color: Theme.muted
                                font.family: Theme.fontFamily
                                font.pixelSize: 9
                            }
                            MouseArea {
                                anchors.fill: parent
                                onClicked: bridge.triggerAction("remove_macro", index)
                            }
                        }
                    }
                }
            }
        }
    }

    // ------------------------------------------------------------- apps
    Component {
        id: appsTab
        Column {
            spacing: 14

            SettingsCard {
                width: scroller.availableWidth
                title: "App Wheel"
                subtitle: "Icons shown in the wheel and Dock."
                icon: "▦"

                Row {
                    spacing: 8
                    Rectangle {
                        width: 128
                        height: 34
                        radius: 10
                        color: Theme.faint
                        border.width: 1
                        border.color: Theme.rim
                        Text {
                            anchors.centerIn: parent
                            text: "Scan installed apps"
                            color: Theme.text
                            font.family: Theme.fontFamily
                            font.pixelSize: 10
                        }
                        MouseArea {
                            anchors.fill: parent
                            onClicked: bridge.triggerAction("scan_apps", null)
                        }
                    }
                    Rectangle {
                        width: 138
                        height: 34
                        radius: 10
                        color: Theme.faint
                        border.width: 1
                        border.color: Theme.rim
                        Text {
                            anchors.centerIn: parent
                            text: "Restore starter set"
                            color: Theme.text
                            font.family: Theme.fontFamily
                            font.pixelSize: 10
                        }
                        MouseArea {
                            anchors.fill: parent
                            onClicked: bridge.triggerAction("starter_apps", null)
                        }
                    }
                }

                Repeater {
                    model: bridge.appWheelApps
                    delegate: Row {
                        width: parent.width
                        spacing: 10
                        Rectangle {
                            width: 30
                            height: 30
                            radius: 9
                            color: Theme.surfaceAlt
                            Image {
                                anchors.fill: parent
                                anchors.margins: 3
                                source: modelData.icon_path ? "file:///" + modelData.icon_path : ""
                                sourceSize.width: 24
                                sourceSize.height: 24
                                fillMode: Image.PreserveAspectFit
                                visible: status === Image.Ready
                            }
                            Text {
                                anchors.centerIn: parent
                                visible: !modelData.icon_path
                                text: (modelData.name || "?").charAt(0).toUpperCase()
                                color: Theme.text
                                font.family: Theme.fontFamily
                                font.pixelSize: 12
                            }
                        }
                        Column {
                            width: parent.width - 80
                            Text {
                                text: modelData.name
                                color: Theme.text
                                font.family: Theme.fontFamily
                                font.pixelSize: 11
                            }
                            Text {
                                text: modelData.exe_path
                                color: Theme.muted
                                font.family: Theme.monoFamily
                                font.pixelSize: 8
                                elide: Text.ElideRight
                                width: parent.width
                            }
                        }
                        Rectangle {
                            width: 28
                            height: 28
                            radius: 8
                            color: Qt.rgba(1, 0.42, 0.42, 0.14)
                            border.width: 1
                            border.color: Theme.rim
                            Text {
                                anchors.centerIn: parent
                                text: "✕"
                                color: Theme.danger
                                font.family: Theme.fontFamily
                                font.pixelSize: 10
                            }
                            MouseArea {
                                anchors.fill: parent
                                onClicked: bridge.triggerAction("remove_app", index)
                            }
                        }
                    }
                }
            }

            SettingsCard {
                width: scroller.availableWidth
                title: "Installed applications"
                subtitle: "Scanned from the Start Menu and App Paths."
                icon: "◫"

                Repeater {
                    model: bridge.installedApps
                    delegate: Row {
                        width: parent.width
                        spacing: 8
                        Text {
                            width: parent.width - 84
                            text: modelData.name
                            color: Theme.text
                            font.family: Theme.fontFamily
                            font.pixelSize: 10
                            elide: Text.ElideRight
                        }
                        Rectangle {
                            width: 64
                            height: 26
                            radius: 8
                            color: Theme.faint
                            border.width: 1
                            border.color: Theme.rim
                            Text {
                                anchors.centerIn: parent
                                text: "Add"
                                color: Theme.accentColor
                                font.family: Theme.fontFamily
                                font.pixelSize: 9
                            }
                            MouseArea {
                                anchors.fill: parent
                                onClicked: bridge.triggerAction("add_app", modelData)
                            }
                        }
                    }
                }

                Text {
                    visible: bridge.installedApps.length === 0
                    text: "No apps scanned yet."
                    color: Theme.muted
                    font.family: Theme.fontFamily
                    font.pixelSize: 10
                }
            }
        }
    }

    // --------------------------------------------------------- profiles
    Component {
        id: profilesTab
        Column {
            spacing: 14

            SettingsCard {
                width: scroller.availableWidth
                title: "Profiles"
                subtitle: "Separate sensitivity and calibration per person."
                icon: "◉"

                Repeater {
                    model: bridge.profileNames
                    delegate: Row {
                        width: parent.width
                        spacing: 8
                        Text {
                            width: parent.width - 160
                            text: modelData
                            color: modelData === bridge.activeProfile ? Theme.accentColor : Theme.text
                            font.family: Theme.fontFamily
                            font.pixelSize: 12
                            font.weight: modelData === bridge.activeProfile
                                         ? Font.DemiBold : Font.Normal
                        }
                        Rectangle {
                            width: 70
                            height: 28
                            radius: 8
                            color: Theme.faint
                            border.width: 1
                            border.color: Theme.rim
                            Text {
                                anchors.centerIn: parent
                                text: "Switch"
                                color: Theme.text
                                font.family: Theme.fontFamily
                                font.pixelSize: 9
                            }
                            MouseArea {
                                anchors.fill: parent
                                onClicked: bridge.triggerAction("switch_profile", modelData)
                            }
                        }
                        Rectangle {
                            width: 64
                            height: 28
                            radius: 8
                            color: Qt.rgba(1, 0.42, 0.42, 0.10)
                            border.width: 1
                            border.color: Theme.rim
                            Text {
                                anchors.centerIn: parent
                                text: "Delete"
                                color: Theme.danger
                                font.family: Theme.fontFamily
                                font.pixelSize: 9
                            }
                            MouseArea {
                                anchors.fill: parent
                                onClicked: bridge.triggerAction("delete_profile", modelData)
                            }
                        }
                    }
                }

                Row {
                    spacing: 8
                    TextField {
                        id: profileField
                        width: 220
                        placeholderText: "New profile name"
                    }
                    Rectangle {
                        width: 96
                        height: 36
                        radius: 10
                        color: Theme.accentColor
                        Text {
                            anchors.centerIn: parent
                            text: "Create"
                            color: "#0c0f14"
                            font.family: Theme.fontFamily
                            font.pixelSize: 10
                            font.weight: Font.DemiBold
                        }
                        MouseArea {
                            anchors.fill: parent
                            onClicked: bridge.triggerAction("create_profile", profileField.text)
                        }
                    }
                }

                Text {
                    text: "Dominant hand"
                    color: Theme.muted
                    font.family: Theme.fontFamily
                    font.pixelSize: 10
                }

                Row {
                    spacing: 8
                    Repeater {
                        model: ["left", "right"]
                        delegate: Rectangle {
                            width: 100
                            height: 34
                            radius: 10
                            color: bridge.dominantHand === modelData
                                   ? Qt.rgba(0.38, 0.65, 0.98, 0.25) : Theme.faint
                            border.width: 1
                            border.color: bridge.dominantHand === modelData
                                          ? Theme.accentColor : Theme.rim
                            Text {
                                anchors.centerIn: parent
                                text: modelData.charAt(0).toUpperCase() + modelData.slice(1)
                                color: Theme.text
                                font.family: Theme.fontFamily
                                font.pixelSize: 10
                            }
                            MouseArea {
                                anchors.fill: parent
                                onClicked: bridge.submitSetting("dominant_hand", modelData)
                            }
                        }
                    }
                }
            }
        }
    }

    // ------------------------------------------------------ calibration
    Component {
        id: calibrationTab
        Column {
            spacing: 14

            SettingsCard {
                width: scroller.availableWidth
                title: "Hand calibration"
                subtitle: "Records point, pinch, fist, peace and palm poses."
                icon: "✛"

                Text {
                    text: bridge.handCalibrated ? "Calibrated" : "Not calibrated yet"
                    color: bridge.handCalibrated ? Theme.success : Theme.muted
                    font.family: Theme.fontFamily
                    font.pixelSize: 11
                }

                Row {
                    spacing: 8
                    Rectangle {
                        width: 150
                        height: 36
                        radius: 10
                        color: Theme.accentColor
                        Text {
                            anchors.centerIn: parent
                            text: "Start calibration"
                            color: "#0c0f14"
                            font.family: Theme.fontFamily
                            font.pixelSize: 10
                            font.weight: Font.DemiBold
                        }
                        MouseArea {
                            anchors.fill: parent
                            onClicked: bridge.triggerAction("start_hand_calibration", null)
                        }
                    }
                }
            }

            SettingsCard {
                width: scroller.availableWidth
                title: "Eye calibration (9 points)"
                subtitle: "Coarse pointing (±100–150 px). Good for large targets, the Radial Menu and the Dock. Hand gestures stay active."
                icon: "◉"

                Text {
                    text: bridge.eyeCalibrated ? "Calibrated" : "Not calibrated yet"
                    color: bridge.eyeCalibrated ? Theme.success : Theme.muted
                    font.family: Theme.fontFamily
                    font.pixelSize: 11
                }

                Rectangle {
                    width: 160
                    height: 36
                    radius: 10
                    color: Theme.faint
                    border.width: 1
                    border.color: Theme.rim
                    Text {
                        anchors.centerIn: parent
                        text: "Start 9-dot calibration"
                        color: Theme.text
                        font.family: Theme.fontFamily
                        font.pixelSize: 10
                    }
                    MouseArea {
                        anchors.fill: parent
                        onClicked: bridge.triggerAction("start_eye_calibration", null)
                    }
                }
            }

            SettingsCard {
                width: scroller.availableWidth
                title: "Microphone check"
                subtitle: "Clap detection and dictation use the default microphone."
                icon: "◍"

                Row {
                    spacing: 8
                    Rectangle {
                        width: 130
                        height: 34
                        radius: 10
                        color: Theme.faint
                        border.width: 1
                        border.color: Theme.rim
                        Text {
                            anchors.centerIn: parent
                            text: "Test microphone"
                            color: Theme.text
                            font.family: Theme.fontFamily
                            font.pixelSize: 10
                        }
                        MouseArea {
                            anchors.fill: parent
                            onClicked: bridge.triggerAction("mic_test", null)
                        }
                    }
                }

                Text {
                    text: "Microphone " + (bridge.microphoneAvailable ? "detected" : "not detected")
                    color: bridge.microphoneAvailable ? Theme.success : Theme.warning
                    font.family: Theme.fontFamily
                    font.pixelSize: 10
                }
            }
        }
    }

    // -------------------------------------------------------- appearance
    Component {
        id: appearanceTab
        Column {
            spacing: 14

            SettingsCard {
                width: scroller.availableWidth
                title: "Theme"
                subtitle: "Follows Windows; override if you prefer."
                icon: "◐"

                Row {
                    spacing: 8
                    Repeater {
                        model: ["auto", "dark", "light"]
                        delegate: Rectangle {
                            width: 92
                            height: 34
                            radius: 10
                            color: bridge.themeMode === modelData
                                   ? Qt.rgba(0.38, 0.65, 0.98, 0.25) : Theme.faint
                            border.width: 1
                            border.color: bridge.themeMode === modelData
                                          ? Theme.accentColor : Theme.rim
                            Text {
                                anchors.centerIn: parent
                                text: modelData.charAt(0).toUpperCase() + modelData.slice(1)
                                color: Theme.text
                                font.family: Theme.fontFamily
                                font.pixelSize: 10
                            }
                            MouseArea {
                                anchors.fill: parent
                                onClicked: bridge.submitSetting("theme_mode", modelData)
                            }
                        }
                    }
                }
            }

            SettingsCard {
                width: scroller.availableWidth
                title: "Accent"
                icon: "✦"

                Row {
                    spacing: 12
                    Repeater {
                        model: bridge.accentOptions
                        delegate: Item {
                            width: 64
                            height: 64
                            Rectangle {
                                anchors.centerIn: parent
                                width: 44
                                height: 44
                                radius: 22
                                color: Theme.accentSwatch(modelData)
                                border.width: bridge.accent === modelData ? 3 : 1
                                border.color: bridge.accent === modelData
                                              ? Theme.text : Theme.rim
                            }
                            Text {
                                anchors.horizontalCenter: parent.horizontalCenter
                                anchors.bottom: parent.bottom
                                text: modelData.replace("_", " ")
                                color: Theme.muted
                                font.family: Theme.fontFamily
                                font.pixelSize: 8
                            }
                            MouseArea {
                                anchors.fill: parent
                                onClicked: bridge.submitSetting("theme_accent", modelData)
                            }
                        }
                    }
                }
            }

            SettingsCard {
                width: scroller.availableWidth
                title: "Dynamic Island"
                subtitle: "Where the status pill lives."
                icon: "▭"

                Flow {
                    width: parent.width
                    spacing: 8
                    Repeater {
                        model: bridge.diPositionOptions
                        delegate: Rectangle {
                            width: 132
                            height: 34
                            radius: 10
                            color: bridge.diPosition === modelData
                                   ? Qt.rgba(0.38, 0.65, 0.98, 0.25) : Theme.faint
                            border.width: 1
                            border.color: bridge.diPosition === modelData
                                          ? Theme.accentColor : Theme.rim
                            Text {
                                anchors.centerIn: parent
                                text: modelData.replace("_", " ")
                                color: Theme.text
                                font.family: Theme.fontFamily
                                font.pixelSize: 9
                            }
                            MouseArea {
                                anchors.fill: parent
                                onClicked: bridge.submitSetting("di_position", modelData)
                            }
                        }
                    }
                }
            }

            SettingsCard {
                width: scroller.availableWidth
                title: "Cursor"
                icon: "◎"

                SliderRow {
                    width: parent.width
                    label: "Cursor size"
                    value: bridge.cursorSize
                    from: 12
                    to: 48
                    stepSize: 2
                    decimals: 0
                    suffix: " px"
                    onMoved: bridge.submitSetting("cursor_size", Math.round(value))
                }
            }
        }
    }

    // ---------------------------------------------------------- settings
    Component {
        id: settingsTab
        Column {
            spacing: 14

            SettingsCard {
                width: scroller.availableWidth
                title: "Pointer"
                icon: "➤"

                SliderRow {
                    width: parent.width
                    label: "Cursor speed"
                    value: bridge.cursorSpeed
                    from: 0.6
                    to: 2.4
                    onMoved: bridge.submitSetting("cursor_speed", value)
                }
                SliderRow {
                    width: parent.width
                    label: "Acceleration"
                    value: bridge.acceleration
                    from: 1.0
                    to: 2.5
                    onMoved: bridge.submitSetting("acceleration", value)
                }
                SliderRow {
                    width: parent.width
                    label: "Dead zone"
                    value: bridge.deadZone
                    from: 0
                    to: 300
                    stepSize: 1
                    decimals: 0
                    suffix: " ×0.01 px"
                    onMoved: bridge.submitSetting("dead_zone_px", value / 100)
                }
                SliderRow {
                    width: parent.width
                    label: "Gesture cooldown"
                    value: bridge.cooldownMs
                    from: 100
                    to: 900
                    stepSize: 10
                    decimals: 0
                    suffix: " ms"
                    onMoved: bridge.submitSetting("cooldown_ms", Math.round(value))
                }
                SliderRow {
                    width: parent.width
                    label: "Confidence threshold"
                    value: bridge.confidenceThreshold
                    from: 0.4
                    to: 0.95
                    onMoved: bridge.submitSetting("confidence_threshold", value)
                }
            }

            SettingsCard {
                width: scroller.availableWidth
                title: "Behaviour"
                icon: "⚙"

                ToggleRow {
                    width: parent.width
                    label: "Run at Windows startup"
                    description: "Adds a HKCU Run entry"
                    checked: bridge.runAtStartup
                    onToggled: bridge.submitSetting("startup", value)
                }
                ToggleRow {
                    width: parent.width
                    label: "Pause in fullscreen apps"
                    description: "Sleep while games and video players are fullscreen"
                    checked: bridge.fullscreenPause
                    onToggled: bridge.submitSetting("fullscreen_pause", value)
                }
                ToggleRow {
                    width: parent.width
                    label: "Check for updates"
                    description: "Notify only — never installs automatically"
                    checked: bridge.autoUpdate
                    onToggled: bridge.submitSetting("auto_update", value)
                }
                ToggleRow {
                    width: parent.width
                    label: "Share anonymous crash data"
                    description: "Off by default; logs stay on this PC"
                    checked: bridge.analyticsOptIn
                    onToggled: bridge.submitSetting("analytics_optin", value)
                }
            }

            SettingsCard {
                width: scroller.availableWidth
                title: "Audio & camera"
                icon: "◉"

                ToggleRow {
                    width: parent.width
                    label: "Sounds"
                    checked: bridge.soundsEnabled
                    onToggled: bridge.submitSetting("sounds_enabled", value)
                }
                SliderRow {
                    width: parent.width
                    label: "Volume"
                    value: bridge.soundVolume
                    from: 0
                    to: 1
                    onMoved: bridge.submitSetting("sound_volume", value)
                }
                ToggleRow {
                    width: parent.width
                    label: "Mirror the camera"
                    checked: bridge.mirrorCamera
                    onToggled: bridge.submitSetting("mirror_camera", value)
                }
                Row {
                    spacing: 8
                    Text {
                        text: "Camera index"
                        color: Theme.text
                        font.family: Theme.fontFamily
                        font.pixelSize: 11
                        anchors.verticalCenter: parent.verticalCenter
                    }
                    ComboBox {
                        width: 100
                        model: ["0", "1", "2"]
                        currentIndex: Math.min(2, bridge.cameraIndex)
                        onActivated: bridge.submitSetting("camera_index", index)
                    }
                }
            }
        }
    }

    // ------------------------------------------------------------- about
    Component {
        id: aboutTab
        Column {
            spacing: 14

            SettingsCard {
                width: scroller.availableWidth
                title: "Gesturly " + bridge.version
                subtitle: "MIT licensed · 100% local · Windows 10/11 x64"
                icon: "ⓘ"

                Text {
                    width: parent.width
                    wrapMode: Text.WordWrap
                    text: "Every camera frame and microphone buffer stays in RAM on this computer. "
                          + "No frames, audio or transcripts are uploaded, and analytics are off by default."
                    color: Theme.muted
                    font.family: Theme.fontFamily
                    font.pixelSize: 10
                }

                Row {
                    spacing: 8
                    Rectangle {
                        width: 160
                        height: 36
                        radius: 10
                        color: Theme.faint
                        border.width: 1
                        border.color: Theme.rim
                        Text {
                            anchors.centerIn: parent
                            text: "Replay walkthrough"
                            color: Theme.text
                            font.family: Theme.fontFamily
                            font.pixelSize: 10
                        }
                        MouseArea {
                            anchors.fill: parent
                            onClicked: bridge.triggerAction("replay_walkthrough", null)
                        }
                    }
                    Rectangle {
                        width: 140
                        height: 36
                        radius: 10
                        color: Theme.faint
                        border.width: 1
                        border.color: Theme.rim
                        Text {
                            anchors.centerIn: parent
                            text: "Check updates"
                            color: Theme.text
                            font.family: Theme.fontFamily
                            font.pixelSize: 10
                        }
                        MouseArea {
                            anchors.fill: parent
                            onClicked: bridge.triggerAction("check_updates", null)
                        }
                    }
                    Rectangle {
                        width: 140
                        height: 36
                        radius: 10
                        color: Theme.faint
                        border.width: 1
                        border.color: Theme.rim
                        Text {
                            anchors.centerIn: parent
                            text: "Export logs"
                            color: Theme.text
                            font.family: Theme.fontFamily
                            font.pixelSize: 10
                        }
                        MouseArea {
                            anchors.fill: parent
                            onClicked: bridge.triggerAction("export_logs", null)
                        }
                    }
                }
            }

            SettingsCard {
                width: scroller.availableWidth
                title: "Diagnostics"
                icon: "◫"

                Text {
                    text: "State: " + bridge.stateName + "  ·  Models: "
                          + (bridge.modelsReady ? "ready" : "missing")
                          + "  ·  Camera: " + (bridge.cameraAvailable ? "ok" : "unavailable")
                          + "  ·  Microphone: " + (bridge.microphoneAvailable ? "ok" : "unavailable")
                    color: Theme.muted
                    font.family: Theme.monoFamily
                    font.pixelSize: 9
                    width: parent.width
                    wrapMode: Text.WordWrap
                }
            }
        }
    }
}
