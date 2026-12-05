import QtQuick
import "../styles"

GlassSurface {
    id: banner

    width: 360
    height: 136
    cornerRadius: 22

    Rectangle {
        id: ring
        anchors.left: parent.left
        anchors.leftMargin: 22
        anchors.verticalCenter: parent.verticalCenter
        width: 72
        height: 72
        radius: 36
        color: "transparent"
        border.width: 3
        border.color: Theme.warning

        Text {
            anchors.centerIn: parent
            text: Math.max(0, Math.ceil(bridge.countdownValue))
            color: Theme.text
            font.family: Theme.fontFamily
            font.pixelSize: 24
            font.weight: Font.Bold
        }
    }

    Column {
        anchors.left: ring.right
        anchors.leftMargin: 18
        anchors.verticalCenter: parent.verticalCenter
        spacing: 4

        Text {
            text: "Locking in " + Math.max(0, Math.ceil(bridge.countdownValue)) + "s"
            color: Theme.text
            font.family: Theme.fontFamily
            font.pixelSize: 15
            font.weight: Font.DemiBold
        }
        Text {
            text: "Raise an open palm or press Cancel."
            color: Theme.muted
            font.family: Theme.fontFamily
            font.pixelSize: 10
            width: 200
            wrapMode: Text.WordWrap
        }
    }

    Rectangle {
        anchors.right: parent.right
        anchors.rightMargin: 20
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 20
        width: 96
        height: 34
        radius: 11
        color: Qt.rgba(1, 1, 1, 0.10)
        border.width: 1
        border.color: Theme.rim

        Text {
            anchors.centerIn: parent
            text: "Cancel"
            color: Theme.text
            font.family: Theme.fontFamily
            font.pixelSize: 11
        }

        MouseArea {
            anchors.fill: parent
            onClicked: bridge.triggerAction("cancel_lock", null)
        }
    }
}
