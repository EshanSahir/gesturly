import QtQuick
import "../styles"

Item {
    id: overlay

    width: Math.min(940, parent ? parent.width * 0.82 : 940)
    height: Math.min(560, parent ? parent.height * 0.8 : 560)

    Rectangle {
        anchors.fill: parent
        radius: 26
        color: Qt.rgba(0.04, 0.05, 0.07, 0.86)
        border.width: 1
        border.color: Theme.rim
    }

    Text {
        x: 28
        y: 22
        text: "Eye calibration"
        color: Theme.text
        font.family: Theme.fontFamily
        font.pixelSize: 20
        font.weight: Font.DemiBold
    }

    Text {
        anchors.right: parent.right
        anchors.rightMargin: 28
        y: 30
        text: "Look at each dot, then pinch or click to capture · coarse pointing ±100–150 px"
        color: Theme.muted
        font.family: Theme.fontFamily
        font.pixelSize: 10
    }

    Grid {
        id: dots
        anchors.centerIn: parent
        columns: 3
        spacing: 44

        Repeater {
            model: 9
            delegate: Item {
                width: 64
                height: 64

                readonly property bool active: index === bridge.calibrationIndex
                readonly property bool done: index < bridge.calibrationIndex

                Rectangle {
                    anchors.centerIn: parent
                    width: parent.width
                    height: parent.height
                    radius: width / 2
                    color: active ? Qt.rgba(0.38, 0.65, 0.98, 0.35)
                                  : done ? Qt.rgba(0.29, 0.87, 0.50, 0.18)
                                         : Qt.rgba(1, 1, 1, 0.05)
                    border.width: active ? 2 : 1
                    border.color: active ? Theme.accentColor : Theme.rim

                    Behavior on color { ColorAnimation { duration: 180 } }
                }

                Rectangle {
                    anchors.centerIn: parent
                    width: 10
                    height: 10
                    radius: 5
                    color: active ? Theme.accentColor : done ? Theme.success : Theme.muted
                }

                MouseArea {
                    anchors.fill: parent
                    onClicked: bridge.triggerAction("eye_calibration_point", index)
                }
            }
        }
    }

    Rectangle {
        anchors.right: parent.right
        anchors.rightMargin: 24
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 22
        width: 104
        height: 34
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
            onClicked: bridge.triggerAction("eye_calibration_cancel", null)
        }
    }
}
