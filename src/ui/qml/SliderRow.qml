import QtQuick
import QtQuick.Controls.Basic
import "../styles"

Item {
    id: row

    property string label: ""
    property real value: 0
    property real from: 0
    property real to: 1
    property real stepSize: 0.01
    property string suffix: ""
    property int decimals: 2
    signal moved(real value)

    implicitHeight: 50

    Text {
        id: caption
        anchors.left: parent.left
        anchors.top: parent.top
        text: row.label
        color: Theme.text
        font.family: Theme.fontFamily
        font.pixelSize: 12
    }

    Text {
        anchors.right: parent.right
        anchors.top: parent.top
        text: row.value.toFixed(row.decimals) + row.suffix
        color: Theme.accentColor
        font.family: Theme.fontFamily
        font.pixelSize: 11
    }

    Slider {
        anchors.top: caption.bottom
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.topMargin: 4
        from: row.from
        to: row.to
        stepSize: row.stepSize
        value: row.value
        onMoved: row.moved(value)
    }
}
