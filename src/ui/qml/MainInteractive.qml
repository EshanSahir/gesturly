import QtQuick
import "../styles"

Item {
    id: root
    width: 1920
    height: 1080

    Binding { target: Theme; property: "dark"; value: bridge.darkTheme }
    Binding { target: Theme; property: "mode"; value: bridge.themeMode }
    Binding { target: Theme; property: "accentName"; value: bridge.accent }

    // Clicking the scrim closes any modal (overlay_background in app.py).
    MouseArea {
        anchors.fill: parent
        onClicked: bridge.triggerAction("overlay_background", null)
    }

    Loader {
        id: loader
        anchors.centerIn: parent
        sourceComponent: {
            switch (bridge.overlayMode) {
            case "app_wheel": return appWheel
            case "dock": return dockView
            case "radial": return radialMenu
            case "cheat_sheet": return cheatSheet
            case "lock_countdown": return lockCountdown
            case "power_confirm": return powerConfirm
            case "eye_calibration": return eyeCalibration
            }
            return null
        }
    }

    Component { id: appWheel; AppWheel {} }
    Component { id: dockView; DockView {} }
    Component { id: radialMenu; RadialMenu {} }
    Component { id: cheatSheet; CheatSheet {} }
    Component { id: lockCountdown; LockCountdownBanner {} }
    Component { id: powerConfirm; ConfirmationDialog {} }
    Component { id: eyeCalibration; EyeCalibrationOverlay {} }
}
