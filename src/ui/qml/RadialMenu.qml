import QtQuick
import "../styles"

Item {
    id: radial
    width: 260
    height: 260

    property var items: [
        { label: "Eye mode", glyph: "◎", action: "toggle_eye_mode" },
        { label: "Dictation", glyph: "◍", action: "toggle_dictation" },
        { label: "Undo", glyph: "↶", action: "undo" },
        { label: "Redo", glyph: "↷", action: "redo" },
        { label: "Power", glyph: "⏻", action: "power_menu" },
        { label: "Settings", glyph: "⚙", action: "open_settings" }
    ]

    Rectangle {
        anchors.centerIn: parent
        width: parent.width
        height: parent.height
        radius: width / 2
        color: Qt.rgba(0.05, 0.06, 0.08, 0.74)
        border.width: 1
        border.color: Theme.rim
    }

    Rectangle {
        anchors.centerIn: parent
        width: 74
        height: 74
        radius: 37
        color: Qt.rgba(1, 1, 1, 0.05)
        border.width: 1
        border.color: Theme.rim

        Text {
            anchors.centerIn: parent
            text: "Gesturly"
            color: Theme.muted
            font.family: Theme.fontFamily
            font.pixelSize: 9
            horizontalAlignment: Text.AlignHCenter
        }
    }

    Repeater {
        model: radial.items
        delegate: Item {
            id: wedge
            width: 84
            height: 84

            property real angle: (index / radial.items.length) * Math.PI * 2 - Math.PI / 2
            property real cx: radial.width / 2 + Math.cos(angle) * 90 - width / 2
            property real cy: radial.height / 2 + Math.sin(angle) * 90 - height / 2

            readonly property bool hovered: {
                var dx = bridge.cursorX - (radial.x + cx + width / 2)
                var dy = bridge.cursorY - (radial.y + cy + height / 2)
                return Math.sqrt(dx * dx + dy * dy) < 46
            }

            x: cx
            y: cy
            scale: hovered ? 1.12 : 1.0

            Behavior on scale { NumberAnimation { duration: 120 } }

            Rectangle {
                anchors.fill: parent
                radius: 18
                color: wedge.hovered ? Qt.rgba(1, 1, 1, 0.16) : Qt.rgba(1, 1, 1, 0.06)
                border.width: 1
                border.color: Theme.rim

                Column {
                    anchors.centerIn: parent
                    spacing: 2
                    Text {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: modelData.glyph
                        color: Theme.text
                        font.family: Theme.fontFamily
                        font.pixelSize: 18
                    }
                    Text {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: modelData.label
                        color: Theme.muted
                        font.family: Theme.fontFamily
                        font.pixelSize: 9
                    }
                }
            }

            MouseArea {
                anchors.fill: parent
                onClicked: bridge.triggerAction(modelData.action, null)
            }
        }
    }

    Text {
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: -18
        text: "Pinch to choose · Fist to close"
        color: Theme.muted
        font.family: Theme.fontFamily
        font.pixelSize: 10
    }
}
