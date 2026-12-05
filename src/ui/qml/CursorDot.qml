import QtQuick
import "../styles"

Item {
    id: dot

    property string cursorMode: bridge.cursorMode
    property bool errorState: bridge.cursorError
    property int baseSize: Math.max(14, bridge.cursorSize)
    property bool hand: bridge.handPresent

    width: cursorMode === "scroll" ? baseSize * 0.75 : baseSize
    height: cursorMode === "scroll" ? baseSize * 1.35 : baseSize
    opacity: (bridge.cursorVisible || errorState) ? 1.0 : 0.0
    z: 5000

    Behavior on width { NumberAnimation { duration: 150; easing.type: Easing.OutCubic } }
    Behavior on height { NumberAnimation { duration: 150; easing.type: Easing.OutCubic } }
    Behavior on opacity { NumberAnimation { duration: 200 } }

    Rectangle {
        id: pill
        anchors.fill: parent
        radius: width / 2
        color: dot.cursorMode === "drag"
               ? Qt.rgba(0.4, 0.85, 0.6, 0.95)
               : dot.errorState
                 ? Qt.rgba(1.0, 0.42, 0.42, 0.9)
                 : Qt.rgba(1, 1, 1, 0.16)
        border.width: 1
        border.color: Theme.rimStrong

        Behavior on color { ColorAnimation { duration: 150 } }
    }

    Rectangle {
        width: Math.max(2, dot.baseSize * 0.12)
        height: width
        radius: width / 2
        anchors.centerIn: parent
        color: Theme.accentColor
    }

    // Brief expanding ripple on click.
    Rectangle {
        id: ripple
        anchors.centerIn: parent
        width: dot.width
        height: dot.height
        radius: width / 2
        color: "transparent"
        border.width: 2
        border.color: Theme.accentColor
        opacity: 0.0

        ParallelAnimation {
            id: rippleAnimation
            running: false
            NumberAnimation {
                target: ripple; property: "scale"; from: 1.0; to: 2.4
                duration: 420; easing.type: Easing.OutCubic
            }
            NumberAnimation {
                target: ripple; property: "opacity"; from: 0.55; to: 0.0
                duration: 420; easing.type: Easing.OutCubic
            }
        }
    }

    SequentialAnimation {
        id: errorPulse
        loops: Animation.Infinite
        running: dot.errorState && !bridge.handPresent
        NumberAnimation { target: dot; property: "opacity"; to: 0.35; duration: 500 }
        NumberAnimation { target: dot; property: "opacity"; to: 1.0; duration: 500 }
        onStopped: dot.opacity = 1.0
    }

    Connections {
        target: bridge
        function onClickPulse() { rippleAnimation.restart() }
    }
}
