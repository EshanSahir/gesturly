import QtQuick
import QtQuick.Controls.Basic
import "../styles"

Item {
    id: wizard
    width: 880
    height: 640

    Binding { target: Theme; property: "dark"; value: bridge.darkTheme }
    Binding { target: Theme; property: "mode"; value: bridge.themeMode }
    Binding { target: Theme; property: "accentName"; value: bridge.accent }

    property int step: 0
    property int lastStep: 12
    property string profileName: "Default"
    property string chosenHand: bridge.dominantHand
    property bool starterAppsPicked: true

    Rectangle {
        anchors.fill: parent
        color: Theme.panel
    }

    // ------------------------------------------------------------- header
    Text {
        x: 36
        y: 28
        text: "Gesturly"
        color: Theme.text
        font.family: Theme.fontFamily
        font.pixelSize: 18
        font.weight: Font.DemiBold
    }

    Text {
        x: 130
        y: 34
        text: "Step " + (wizard.step + 1) + " of " + (wizard.lastStep + 1)
        color: Theme.muted
        font.family: Theme.fontFamily
        font.pixelSize: 10
    }

    Rectangle {
        x: 36
        y: 58
        width: parent.width - 72
        height: 4
        radius: 2
        color: Theme.faint
        Rectangle {
            width: parent.width * (wizard.step + 1) / (wizard.lastStep + 1)
            height: parent.height
            radius: 2
            color: Theme.accentColor
            Behavior on width { NumberAnimation { duration: 250; easing.type: Easing.OutCubic } }
        }
    }

    // -------------------------------------------------------------- pages
    Item {
        id: pageArea
        anchors.top: parent.top
        anchors.topMargin: 92
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: footer.top
        anchors.margins: 36

        // 0 — welcome
        Column {
            anchors.centerIn: parent
            width: parent.width
            spacing: 18
            visible: wizard.step === 0
            Text {
                width: parent.width
                text: "Control your desktop through air."
                color: Theme.text
                font.family: Theme.fontFamily
                font.pixelSize: 32
                font.weight: Font.DemiBold
                wrapMode: Text.WordWrap
            }
            Text {
                width: parent.width * 0.8
                text: "Gesturly uses your webcam and microphone locally. Point, pinch, scroll and "
                      + "switch windows without touching the mouse. Nothing leaves this computer."
                color: Theme.muted
                font.family: Theme.fontFamily
                font.pixelSize: 13
                wrapMode: Text.WordWrap
                lineHeight: 1.35
            }
            Row {
                spacing: 8
                Repeater {
                    model: ["100% offline", "MediaPipe", "Whisper int8", "MIT"]
                    delegate: Rectangle {
                        width: 118
                        height: 30
                        radius: 9
                        color: Theme.faint
                        border.width: 1
                        border.color: Theme.rim
                        Text {
                            anchors.centerIn: parent
                            text: modelData
                            color: Theme.muted
                            font.family: Theme.fontFamily
                            font.pixelSize: 10
                        }
                    }
                }
            }
        }

        // 1 — models
        Column {
            width: parent.width
            spacing: 14
            visible: wizard.step === 1
            Text { text: "Download tracking models"; color: Theme.text; font.family: Theme.fontFamily; font.pixelSize: 22; font.weight: Font.DemiBold }
            Text {
                width: parent.width * 0.85
                text: "Two MediaPipe bundles (~12 MB total) are stored in %LOCALAPPDATA%\\Gesturly\\models. "
                      + "Whisper downloads later, only when you first dictate."
                color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 12; wrapMode: Text.WordWrap
            }
            Rectangle {
                width: parent.width * 0.85
                height: 14
                radius: 7
                color: Theme.faint
                Rectangle {
                    width: parent.width * bridge.downloadProgress / 100
                    height: parent.height
                    radius: 7
                    color: Theme.accentColor
                    Behavior on width { NumberAnimation { duration: 200 } }
                }
            }
            Row {
                spacing: 10
                Text {
                    text: bridge.modelsReady ? "Models ready ✓" : bridge.downloadProgress + "%"
                    color: bridge.modelsReady ? Theme.success : Theme.muted
                    font.family: Theme.fontFamily
                    font.pixelSize: 11
                    anchors.verticalCenter: parent.verticalCenter
                }
                Rectangle {
                    width: 140
                    height: 34
                    radius: 10
                    color: Theme.faint
                    border.width: 1
                    border.color: Theme.rim
                    Text { anchors.centerIn: parent; text: "Download models"; color: Theme.text; font.family: Theme.fontFamily; font.pixelSize: 10 }
                    MouseArea { anchors.fill: parent; onClicked: bridge.triggerAction("download_models", null) }
                }
            }
        }

        // 2 — camera
        Column {
            width: parent.width
            spacing: 14
            visible: wizard.step === 2
            Text { text: "Camera check"; color: Theme.text; font.family: Theme.fontFamily; font.pixelSize: 22; font.weight: Font.DemiBold }
            Text {
                width: parent.width * 0.85
                text: "Sit about 60–90 cm from the camera with your hand in frame, palm toward the lens. "
                      + "Regular lighting is enough; no depth camera is needed."
                color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 12; wrapMode: Text.WordWrap
            }
            Row {
                spacing: 12
                Rectangle {
                    width: 150; height: 36; radius: 10; color: Theme.faint; border.width: 1; border.color: Theme.rim
                    Text { anchors.centerIn: parent; text: "Test camera"; color: Theme.text; font.family: Theme.fontFamily; font.pixelSize: 10 }
                    MouseArea { anchors.fill: parent; onClicked: bridge.triggerAction("test_camera", null) }
                }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: bridge.cameraAvailable ? "Camera detected ✓" : "No camera detected"
                    color: bridge.cameraAvailable ? Theme.success : Theme.warning
                    font.family: Theme.fontFamily
                    font.pixelSize: 11
                }
            }
            Text {
                text: "Camera preview will appear in the corner once enabled in Settings."
                color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 10
            }
        }

        // 3 — mic
        Column {
            width: parent.width
            spacing: 14
            visible: wizard.step === 3
            Text { text: "Microphone check"; color: Theme.text; font.family: Theme.fontFamily; font.pixelSize: 22; font.weight: Font.DemiBold }
            Text {
                width: parent.width * 0.85
                text: "Clap detection wakes Gesturly, and dictation uses a local Whisper model. "
                      + "Test that your default microphone is available."
                color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 12; wrapMode: Text.WordWrap
            }
            Row {
                spacing: 12
                Rectangle {
                    width: 150; height: 36; radius: 10; color: Theme.faint; border.width: 1; border.color: Theme.rim
                    Text { anchors.centerIn: parent; text: "Test microphone"; color: Theme.text; font.family: Theme.fontFamily; font.pixelSize: 10 }
                    MouseArea { anchors.fill: parent; onClicked: bridge.triggerAction("mic_test", null) }
                }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: bridge.microphoneAvailable ? "Microphone detected ✓" : "No microphone detected"
                    color: bridge.microphoneAvailable ? Theme.success : Theme.warning
                    font.family: Theme.fontFamily
                    font.pixelSize: 11
                }
            }
        }

        // 4 — profile name
        Column {
            width: parent.width
            spacing: 14
            visible: wizard.step === 4
            Text { text: "Name your profile"; color: Theme.text; font.family: Theme.fontFamily; font.pixelSize: 22; font.weight: Font.DemiBold }
            Text {
                text: "Profiles keep sensitivity and calibration separate for each person."
                color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 12
            }
            TextField {
                width: 320
                text: wizard.profileName
                placeholderText: "Profile name"
                onTextChanged: wizard.profileName = text
            }
        }

        // 5 — dominant hand
        Column {
            width: parent.width
            spacing: 14
            visible: wizard.step === 5
            Text { text: "Which hand do you point with?"; color: Theme.text; font.family: Theme.fontFamily; font.pixelSize: 22; font.weight: Font.DemiBold }
            Row {
                spacing: 10
                Repeater {
                    model: ["left", "right"]
                    delegate: Rectangle {
                        width: 180; height: 90; radius: 16
                        color: wizard.chosenHand === modelData ? Qt.rgba(0.38, 0.65, 0.98, 0.22)
                                                               : Theme.faint
                        border.width: 1
                        border.color: wizard.chosenHand === modelData ? Theme.accentColor : Theme.rim
                        Column {
                            anchors.centerIn: parent
                            spacing: 4
                            Text { anchors.horizontalCenter: parent.horizontalCenter; text: modelData === "left" ? "☜" : "☞"; color: Theme.text; font.pixelSize: 24 }
                            Text { anchors.horizontalCenter: parent.horizontalCenter; text: modelData.charAt(0).toUpperCase() + modelData.slice(1); color: Theme.text; font.family: Theme.fontFamily; font.pixelSize: 11 }
                        }
                        MouseArea {
                            anchors.fill: parent
                            onClicked: { wizard.chosenHand = modelData; bridge.submitSetting("dominant_hand", modelData) }
                        }
                    }
                }
            }
        }

        // 6 — hand calibration
        Column {
            width: parent.width
            spacing: 12
            visible: wizard.step === 6
            Text { text: "Hand calibration"; color: Theme.text; font.family: Theme.fontFamily; font.pixelSize: 22; font.weight: Font.DemiBold }
            Text {
                width: parent.width * 0.85
                text: "We record five poses to tune pinch distance and finger detection. "
                      + "You can redo this any time in Settings → Calibration."
                color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 12; wrapMode: Text.WordWrap
            }
            Repeater {
                model: ["Point ☝", "Pinch ◉", "Fist ✊", "Peace ✌", "Palm ✋"]
                delegate: Text {
                    text: "•  " + modelData
                    color: bridge.handCalibrated ? Theme.success : Theme.muted
                    font.family: Theme.fontFamily
                    font.pixelSize: 12
                }
            }
            Rectangle {
                width: 170; height: 36; radius: 10
                color: bridge.handCalibrated ? Theme.faint : Theme.accentColor
                border.width: 1
                border.color: Theme.rim
                Text {
                    anchors.centerIn: parent
                    text: bridge.handCalibrated ? "Recalibrate" : "Start calibration"
                    color: bridge.handCalibrated ? Theme.text : "#0c0f14"
                    font.family: Theme.fontFamily
                    font.pixelSize: 10
                    font.weight: Font.DemiBold
                }
                MouseArea { anchors.fill: parent; onClicked: bridge.triggerAction("start_hand_calibration", null) }
            }
        }

        // 7 — eye calibration
        Column {
            width: parent.width
            spacing: 12
            visible: wizard.step === 7
            Text { text: "Eye mode (optional)"; color: Theme.text; font.family: Theme.fontFamily; font.pixelSize: 22; font.weight: Font.DemiBold }
            Text {
                width: parent.width * 0.85
                text: "Coarse pointing (±100–150 px) is ideal for large buttons, the Radial Menu and the Dock. "
                      + "Hand gestures stay active for fine adjustments. You can skip this and add it later."
                color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 12; wrapMode: Text.WordWrap
            }
            Rectangle {
                width: 180; height: 36; radius: 10; color: Theme.faint; border.width: 1; border.color: Theme.rim
                Text { anchors.centerIn: parent; text: bridge.eyeCalibrated ? "Recalibrate eyes" : "Start 9-dot calibration"; color: Theme.text; font.family: Theme.fontFamily; font.pixelSize: 10 }
                MouseArea { anchors.fill: parent; onClicked: bridge.triggerAction("start_eye_calibration", null) }
            }
            Text { text: "Skippable — hand control works without it."; color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 10 }
        }

        // 8 — dictation
        Column {
            width: parent.width
            spacing: 12
            visible: wizard.step === 8
            Text { text: "Dictation (optional)"; color: Theme.text; font.family: Theme.fontFamily; font.pixelSize: 22; font.weight: Font.DemiBold }
            Text {
                width: parent.width * 0.85
                text: "Whisper base runs locally in int8. The first use downloads ~145 MB. "
                      + "Choose the language you will dictate in."
                color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 12; wrapMode: Text.WordWrap
            }
            Row {
                spacing: 10
                Text { text: "Language"; color: Theme.text; font.family: Theme.fontFamily; font.pixelSize: 11; anchors.verticalCenter: parent.verticalCenter }
                ComboBox {
                    width: 160
                    model: ["en", "de", "fr", "es", "it", "pt", "nl", "pl", "ja", "zh"]
                    currentIndex: Math.max(0, model.indexOf(bridge.sttLanguage))
                    onActivated: bridge.submitSetting("stt_language", currentText)
                }
                Rectangle {
                    width: 120; height: 34; radius: 10; color: Theme.faint; border.width: 1; border.color: Theme.rim
                    Text { anchors.centerIn: parent; text: "Test dictation"; color: Theme.text; font.family: Theme.fontFamily; font.pixelSize: 10 }
                    MouseArea { anchors.fill: parent; onClicked: bridge.triggerAction("toggle_dictation", null) }
                }
            }
            Text { text: "Skippable — you can start dictation later with a double ear tap."; color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 10 }
        }

        // 9 — try it
        Column {
            width: parent.width
            spacing: 12
            visible: wizard.step === 9
            Text { text: "Try these five"; color: Theme.text; font.family: Theme.fontFamily; font.pixelSize: 22; font.weight: Font.DemiBold }
            Repeater {
                model: [
                    ["☝", "Point", "Index only — move the cursor"],
                    ["◉", "Pinch", "Thumb + index — click"],
                    ["✌", "Peace", "Scroll up and down"],
                    ["✊", "Fist", "Hold to grab the active window"],
                    ["✋", "Palm", "Swipe sideways — Alt+Tab"]
                ]
                delegate: Row {
                    spacing: 10
                    Rectangle {
                        width: 32; height: 32; radius: 9; color: Theme.faint; border.width: 1; border.color: Theme.rim
                        Text { anchors.centerIn: parent; text: modelData[0]; color: Theme.text; font.pixelSize: 15 }
                    }
                    Column {
                        Text { text: modelData[1]; color: Theme.text; font.family: Theme.fontFamily; font.pixelSize: 11 }
                        Text { text: modelData[2]; color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 9 }
                    }
                }
            }
        }

        // 10 — starter apps
        Column {
            width: parent.width
            spacing: 12
            visible: wizard.step === 10
            Text { text: "Pick starter apps"; color: Theme.text; font.family: Theme.fontFamily; font.pixelSize: 22; font.weight: Font.DemiBold }
            Text {
                width: parent.width * 0.85
                text: "These appear in the App Wheel and Dock. Replace them in Settings → Apps."
                color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 12; wrapMode: Text.WordWrap
            }
            Row {
                spacing: 10
                Repeater {
                    model: ["Browser", "Explorer", "Terminal", "Notepad", "Calculator"]
                    delegate: Rectangle {
                        width: 110; height: 70; radius: 14; color: Theme.faint; border.width: 1; border.color: Theme.rim
                        Column {
                            anchors.centerIn: parent
                            spacing: 4
                            Text { anchors.horizontalCenter: parent.horizontalCenter; text: "▦"; color: Theme.accentColor; font.pixelSize: 18 }
                            Text { anchors.horizontalCenter: parent.horizontalCenter; text: modelData; color: Theme.text; font.family: Theme.fontFamily; font.pixelSize: 9 }
                        }
                    }
                }
            }
        }

        // 11 — island + accent
        Column {
            width: parent.width
            spacing: 14
            visible: wizard.step === 11
            Text { text: "Island placement & accent"; color: Theme.text; font.family: Theme.fontFamily; font.pixelSize: 22; font.weight: Font.DemiBold }
            Text { text: "Where should the status pill live?"; color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 11 }
            Flow {
                width: parent.width
                spacing: 8
                Repeater {
                    model: bridge.diPositionOptions
                    delegate: Rectangle {
                        width: 128; height: 34; radius: 10
                        color: bridge.diPosition === modelData ? Qt.rgba(0.38, 0.65, 0.98, 0.25) : Theme.faint
                        border.width: 1
                        border.color: bridge.diPosition === modelData ? Theme.accentColor : Theme.rim
                        Text { anchors.centerIn: parent; text: modelData.replace("_", " "); color: Theme.text; font.family: Theme.fontFamily; font.pixelSize: 9 }
                        MouseArea { anchors.fill: parent; onClicked: bridge.submitSetting("di_position", modelData) }
                    }
                }
            }
            Row {
                spacing: 10
                Repeater {
                    model: bridge.accentOptions
                    delegate: Rectangle {
                        width: 40; height: 40; radius: 20
                        color: Theme.accentSwatch(modelData)
                        border.width: bridge.accent === modelData ? 3 : 1
                        border.color: bridge.accent === modelData ? Theme.text : Theme.rim
                        MouseArea { anchors.fill: parent; onClicked: bridge.submitSetting("theme_accent", modelData) }
                    }
                }
            }
        }

        // 12 — ready
        Column {
            anchors.centerIn: parent
            width: parent.width
            spacing: 16
            visible: wizard.step === 12
            Text {
                width: parent.width
                text: "You're ready."
                color: Theme.text
                font.family: Theme.fontFamily
                font.pixelSize: 32
                font.weight: Font.DemiBold
            }
            Text {
                width: parent.width * 0.85
                text: "Gesturly starts asleep. Clap three times, pick Wake from the tray, or open the "
                      + "radial menu with a left fist. Press the cheat sheet gesture any time you forget one."
                color: Theme.muted
                font.family: Theme.fontFamily
                font.pixelSize: 13
                wrapMode: Text.WordWrap
            }
            Text {
                text: "Right-click the tray icon for Wake / Sleep, Lock / Unlock and Settings."
                color: Theme.muted
                font.family: Theme.fontFamily
                font.pixelSize: 11
            }
        }
    }

    // ------------------------------------------------------------- footer
    Row {
        id: footer
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.margins: 32
        spacing: 10
        layoutDirection: Qt.LeftToRight

        Rectangle {
            visible: wizard.step > 0
            width: 96; height: 38; radius: 11; color: Theme.faint; border.width: 1; border.color: Theme.rim
            Text { anchors.centerIn: parent; text: "Back"; color: Theme.text; font.family: Theme.fontFamily; font.pixelSize: 11 }
            MouseArea { anchors.fill: parent; onClicked: wizard.step = Math.max(0, wizard.step - 1) }
        }

        Item { width: Math.max(0, parent.width - 372); height: 1 }

        Rectangle {
            visible: wizard.step < wizard.lastStep
            width: 118; height: 38; radius: 11; color: Theme.faint; border.width: 1; border.color: Theme.rim
            Text { anchors.centerIn: parent; text: "Skip setup"; color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 10 }
            MouseArea { anchors.fill: parent; onClicked: bridge.triggerAction("complete_walkthrough", null) }
        }

        Rectangle {
            width: 128; height: 38; radius: 11; color: Theme.accentColor
            Text {
                anchors.centerIn: parent
                text: wizard.step === wizard.lastStep ? "Finish" : "Continue"
                color: "#0c0f14"
                font.family: Theme.fontFamily
                font.pixelSize: 11
                font.weight: Font.DemiBold
            }
            MouseArea {
                anchors.fill: parent
                onClicked: {
                    if (wizard.step === 4 && wizard.profileName !== "")
                        bridge.triggerAction("rename_profile", wizard.profileName)
                    if (wizard.step === wizard.lastStep) {
                        bridge.triggerAction("complete_walkthrough", null)
                    } else {
                        bridge.triggerAction("walkthrough_step", wizard.step + 1)
                        wizard.step = Math.min(wizard.lastStep, wizard.step + 1)
                    }
                }
            }
        }
    }
}
