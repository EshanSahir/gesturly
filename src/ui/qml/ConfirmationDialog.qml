import QtQuick
import "../styles"

GlassSurface {
    id: dialog

    width: 420
    height: pendingAction ? 250 : 230
    cornerRadius: 22

    property string pendingAction: ""
    property string pendingLabel: ""

    Behavior on height { NumberAnimation { duration: 180 } }

    Text {
        id: title
        anchors.horizontalCenter: parent.horizontalCenter
        y: 28
        text: dialog.pendingAction === ""
              ? "Power options"
              : "Confirm " + dialog.pendingLabel + "?"
        color: Theme.text
        font.family: Theme.fontFamily
        font.pixelSize: 18
        font.weight: Font.DemiBold
    }

    Text {
        anchors.horizontalCenter: parent.horizontalCenter
        y: 58
        width: parent.width - 64
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.WordWrap
        text: dialog.pendingAction === ""
              ? "Choose an action. You will be asked once more before anything happens."
              : "Gesturly is offline. Unsaved work will not be saved."
        color: Theme.muted
        font.family: Theme.fontFamily
        font.pixelSize: 11
    }

    Column {
        visible: dialog.pendingAction === ""
        anchors.top: parent.top
        anchors.topMargin: 92
        anchors.horizontalCenter: parent.horizontalCenter
        spacing: 10

        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: 10

            Repeater {
                model: [
                    { label: "Lock", glyph: "⏻" },
                    { label: "Sleep", glyph: "☾" },
                    { label: "Restart", glyph: "⟳" },
                    { label: "Shut down", glyph: "⏼" }
                ]
                delegate: Rectangle {
                    width: 78
                    height: 74
                    radius: 16
                    color: Qt.rgba(1, 1, 1, 0.07)
                    border.width: 1
                    border.color: Theme.rim

                    Column {
                        anchors.centerIn: parent
                        spacing: 6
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

                    MouseArea {
                        anchors.fill: parent
                        onClicked: {
                            dialog.pendingLabel = modelData.label
                            dialog.pendingAction = modelData.label.toLowerCase().replace(" ", "")
                        }
                    }
                }
            }
        }
    }

    Row {
        visible: dialog.pendingAction !== ""
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 28
        spacing: 12

        Rectangle {
            width: 128
            height: 40
            radius: 12
            color: Theme.faint
            border.width: 1
            border.color: Theme.rim
            Text {
                anchors.centerIn: parent
                text: "Cancel"
                color: Theme.text
                font.family: Theme.fontFamily
                font.pixelSize: 12
            }
            MouseArea {
                anchors.fill: parent
                onClicked: {
                    dialog.pendingAction = ""
                    dialog.pendingLabel = ""
                    bridge.triggerAction("overlay_close", null)
                }
            }
        }

        Rectangle {
            width: 168
            height: 40
            radius: 12
            color: Qt.rgba(1.0, 0.42, 0.42, 0.9)
            Text {
                anchors.centerIn: parent
                text: "Confirm " + dialog.pendingLabel
                color: "#1a1010"
                font.family: Theme.fontFamily
                font.pixelSize: 12
                font.weight: Font.DemiBold
            }
            MouseArea {
                anchors.fill: parent
                onClicked: bridge.triggerAction("power_action", dialog.pendingAction)
            }
        }
    }

    Rectangle {
        visible: dialog.pendingAction === ""
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 24
        width: 110
        height: 36
        radius: 11
        color: Theme.faint
        border.width: 1
        border.color: Theme.rim
        Text {
            anchors.centerIn: parent
            text: "Cancel"
            color: Theme.muted
            font.family: Theme.fontFamily
            font.pixelSize: 11
        }
        MouseArea {
            anchors.fill: parent
            onClicked: bridge.triggerAction("overlay_close", null)
        }
    }
}
