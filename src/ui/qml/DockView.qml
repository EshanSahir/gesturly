import QtQuick
import "../styles"

GlassSurface {
    id: dock

    width: Math.min(760, Math.max(240, bridge.appWheelApps.length * 88 + 32))
    height: 108
    cornerRadius: 26
    fillColor: Qt.rgba(0.05, 0.06, 0.08, 0.78)

    property var apps: bridge.appWheelApps

    Row {
        anchors.centerIn: parent
        spacing: 14
        anchors.verticalCenterOffset: -6

        Repeater {
            model: dock.apps
            delegate: Item {
                width: 72
                height: 72

                readonly property real proximity: {
                    var dx = bridge.cursorX - (dock.x + x + width / 2)
                    var dy = bridge.cursorY - (dock.y + y + height / 2)
                    return Math.sqrt(dx * dx + dy * dy)
                }
                scale: 1.0 + 0.35 * Math.exp(-proximity / 120)
                y: -12 * Math.exp(-proximity / 120)

                Behavior on scale { NumberAnimation { duration: 90 } }
                Behavior on y { NumberAnimation { duration: 90 } }

                Rectangle {
                    anchors.fill: parent
                    radius: 16
                    color: Qt.rgba(1, 1, 1, 0.08)
                    border.width: 1
                    border.color: Theme.rim
                }

                Image {
                    anchors.fill: parent
                    anchors.margins: 10
                    sourceSize.width: 52
                    sourceSize.height: 52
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
                    font.pixelSize: 22
                    font.weight: Font.Bold
                }

                MouseArea {
                    anchors.fill: parent
                    onClicked: bridge.triggerAction("launch_app", modelData.exe_path)
                }
            }
        }
    }

    Text {
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.top: parent.top
        anchors.topMargin: 10
        text: "Dock"
        color: Theme.muted
        font.family: Theme.fontFamily
        font.pixelSize: 11
        font.letterSpacing: 1.2
    }

    Text {
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 8
        text: "Open palm swipe up for the wheel · Fist to close"
        color: Theme.muted
        font.family: Theme.fontFamily
        font.pixelSize: 9
    }
}
