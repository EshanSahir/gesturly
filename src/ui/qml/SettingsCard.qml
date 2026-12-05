import QtQuick
import "../styles"

Rectangle {
    id: card

    property alias title: heading.text
    property alias subtitle: subheading.text
    property string icon: ""
    default property alias content: body.data

    implicitHeight: body.implicitHeight + (heading.visible ? 66 : 28)
    color: Theme.dark ? Qt.rgba(1, 1, 1, 0.035) : Qt.rgba(0, 0, 0, 0.022)
    radius: 16
    border.width: 1
    border.color: Theme.rim

    Row {
        id: headingRow
        x: 18
        y: 16
        spacing: 8

        Text {
            text: card.icon
            visible: card.icon !== ""
            color: Theme.accentColor
            font.family: Theme.fontFamily
            font.pixelSize: 13
            font.weight: Font.DemiBold
            anchors.verticalCenter: parent.verticalCenter
        }

        Column {
            spacing: 1
            Text {
                id: heading
                color: Theme.text
                font.family: Theme.fontFamily
                font.pixelSize: 13
                font.weight: Font.DemiBold
            }
            Text {
                id: subheading
                visible: text !== ""
                color: Theme.muted
                font.family: Theme.fontFamily
                font.pixelSize: 10
                width: card.width - 60
                wrapMode: Text.WordWrap
            }
        }
    }

    Column {
        id: body
        x: 18
        y: headingRow.height + 24
        width: card.width - 36
        spacing: 10
    }
}
