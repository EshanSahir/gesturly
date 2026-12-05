import QtQuick
import QtQuick.Controls.Basic
import "../styles"

Item {
    id: row

    property string label: ""
    property string description: ""
    property bool checked: false
    signal toggled(bool value)

    implicitHeight: description !== "" ? 46 : 34

    Column {
        anchors.left: parent.left
        anchors.verticalCenter: parent.verticalCenter
        spacing: 1
        Text {
            text: row.label
            color: Theme.text
            font.family: Theme.fontFamily
            font.pixelSize: 12
        }
        Text {
            text: row.description
            visible: text !== ""
            color: Theme.muted
            font.family: Theme.fontFamily
            font.pixelSize: 9
            width: row.width - 70
            wrapMode: Text.WordWrap
        }
    }

    Switch {
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        checked: row.checked
        onClicked: row.toggled(checked)
    }
}
