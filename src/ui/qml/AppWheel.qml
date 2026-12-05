import QtQuick
import "../styles"

GlassSurface {
    id: wheel

    width: 480
    height: 480
    cornerRadius: width / 2
    fillColor: Qt.rgba(0.05, 0.06, 0.08, 0.72)
    opacity: 0.98

    property var apps: bridge.appWheelApps
    property int radius: 168

    Text {
        anchors.horizontalCenter: parent.horizontalCenter
        y: 14
        text: "App Wheel"
        color: Theme.muted
        font.family: Theme.fontFamily
        font.pixelSize: 12
        font.letterSpacing: 1.4
    }

    Repeater {
        model: wheel.apps
        delegate: Item {
            id: cell
            width: 76
            height: 76

            property real angle: (index / Math.max(1, wheel.apps.length)) * Math.PI * 2 - Math.PI / 2
            property real cx: wheel.width / 2 + Math.cos(angle) * wheel.radius
            property real cy: wheel.height / 2 + Math.sin(angle) * wheel.radius

            x: cx - width / 2
            y: cy - height / 2

            readonly property real proximity: {
                var dx = bridge.cursorX - (wheel.x + cx)
                var dy = bridge.cursorY - (wheel.y + cy)
                return Math.sqrt(dx * dx + dy * dy)
            }
            scale: 1.0 + 0.5 * Math.exp(-proximity / 90)

            Behavior on scale { NumberAnimation { duration: 90; easing.type: Easing.OutCubic } }

            Rectangle {
                anchors.fill: parent
                radius: 18
                color: Math.abs(cell.proximity) < 70 ? Qt.rgba(1, 1, 1, 0.16)
                                                     : Qt.rgba(1, 1, 1, 0.07)
                border.width: 1
                border.color: Theme.rim
            }

            Image {
                anchors.fill: parent
                anchors.margins: 10
                sourceSize.width: 56
                sourceSize.height: 56
                fillMode: Image.PreserveAspectFit
                source: modelData.icon_path ? "file:///" + modelData.icon_path : ""
                visible: status === Image.Ready
            }

            Text {
                anchors.centerIn: parent
                visible: !modelData.icon_path
                text: (modelData.name || "?").charAt(0).toUpperCase()
                color: Theme.text
                font.family: Theme.fontFamily
                font.pixelSize: 24
                font.weight: Font.Bold
            }

            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.top: parent.bottom
                anchors.topMargin: 2
                text: modelData.name || ""
                color: Theme.muted
                font.family: Theme.fontFamily
                font.pixelSize: 9
                width: 96
                horizontalAlignment: Text.AlignHCenter
                elide: Text.ElideRight
                visible: scale > 1.1
            }

            MouseArea {
                anchors.fill: parent
                onClicked: bridge.triggerAction("launch_app", modelData.exe_path)
            }
        }
    }

    MouseArea {
        anchors.fill: parent
        z: -1
        onClicked: bridge.triggerAction("overlay_close", null)
    }

    Text {
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.top: parent.bottom
        anchors.topMargin: 12
        text: "Open palm swipes for the Dock  ·  Fist to close"
        color: Theme.muted
        font.family: Theme.fontFamily
        font.pixelSize: 10
        font.letterSpacing: 0.4
    }

}
