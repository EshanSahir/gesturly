pragma Singleton
import QtQuick

QtObject {
    id: theme

    property bool dark: true
    property string mode: "auto"
    property string accentName: "frost_white"

    readonly property color accentColor: {
        switch (accentName) {
        case "ocean_blue": return "#2196F3"
        case "sunset_amber": return "#FFA726"
        case "midnight_purple": return "#9575CD"
        default: return "#60A5FA"
        }
    }

    readonly property color tintColor: {
        switch (accentName) {
        case "ocean_blue": return "#1E88E5"
        case "sunset_amber": return "#FF8F00"
        case "midnight_purple": return "#7C4DFF"
        default: return "#E8F4FD"
        }
    }

    readonly property color rim: dark ? Qt.rgba(1, 1, 1, 0.26) : Qt.rgba(0, 0, 0, 0.10)
    readonly property color rimStrong: dark ? Qt.rgba(1, 1, 1, 0.55) : Qt.rgba(1, 1, 1, 0.70)
    readonly property color glass: dark ? Qt.rgba(0.086, 0.094, 0.118, 0.74)
                                         : Qt.rgba(0.973, 0.980, 0.988, 0.80)
    readonly property color glassDeep: dark ? Qt.rgba(0.055, 0.063, 0.086, 0.92)
                                            : Qt.rgba(0.945, 0.955, 0.973, 0.95)
    readonly property color panel: dark ? "#12141a" : "#f2f5f9"
    readonly property color surface: dark ? "#16181e" : "#f8fafc"
    readonly property color surfaceAlt: dark ? "#1f232c" : "#e7edf5"
    readonly property color text: dark ? "#f5f7fa" : "#101418"
    readonly property color muted: dark ? "#a7b0bd" : "#5b6472"
    readonly property color faint: dark ? Qt.rgba(1, 1, 1, 0.06) : Qt.rgba(0, 0, 0, 0.05)
    readonly property color danger: "#FF6B6B"
    readonly property color success: "#4ADE80"
    readonly property color warning: "#FBBF24"

    readonly property int radius: 18
    readonly property int smallRadius: 12
    readonly property int animation: 250
    readonly property int fastAnimation: 150

    readonly property string fontFamily: "Segoe UI"
    readonly property string monoFamily: "Cascadia Mono"

    function accentSwatch(name) {
        switch (name) {
        case "ocean_blue": return "#2196F3"
        case "sunset_amber": return "#FFA726"
        case "midnight_purple": return "#9575CD"
        default: return "#E8F4FD"
        }
    }

    function modeColor(stateName) {
        switch (stateName) {
        case "ACTIVE": return "#4ADE80"
        case "ACTIVE_IDLE": return "#93C5FD"
        case "PAUSED": return "#FBBF24"
        case "LOCKED": return "#F472B6"
        case "EYE_MODE": return "#A78BFA"
        case "STT_MODE": return "#22D3EE"
        default: return "#94A3B8"
        }
    }
}
