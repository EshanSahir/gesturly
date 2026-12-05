import QtQuick
import "../styles"

GlassSurface {
    id: island

    width: expanded ? 340 : 136
    height: expanded ? 78 : 36
    cornerRadius: height / 2
    fillColor: Theme.glass
    shadowOpacity: 0.30
    z: 4000

    property bool hover: {
        if (!bridge.cursorVisible)
            return false
        var parentItem = island.parent
        if (!parentItem)
            return false
        var cx = bridge.cursorX - island.x
        var cy = bridge.cursorY - island.y
        return cx >= -12 && cx <= width + 12 && cy >= -12 && cy <= height + 12
    }

    property bool expanded: bridge.diExpanded || hover || bridge.overlayVisible
    property string modeColor: Theme.modeColor(bridge.stateName)

    Behavior on width { NumberAnimation { duration: 250; easing.type: Easing.OutCubic } }
    Behavior on height { NumberAnimation { duration: 250; easing.type: Easing.OutCubic } }
    Behavior on cornerRadius { NumberAnimation { duration: 250; easing.type: Easing.OutCubic } }
    Behavior on opacity { NumberAnimation { duration: 500 } }

    opacity: 1.0

    // Collapsed row: mode glyph, title, live status dot.
    Item {
        anchors.fill: parent
        visible: !island.expanded

        Row {
            anchors.centerIn: parent
            spacing: 8

            Rectangle {
                width: 6
                height: 6
                radius: 3
                color: island.modeColor
                anchors.verticalCenter: parent.verticalCenter
            }

            Text {
                text: "Gesturly"
                color: Theme.text
                font.family: Theme.fontFamily
                font.pixelSize: 12
                font.weight: Font.DemiBold
                anchors.verticalCenter: parent.verticalCenter
            }
        }
    }

    // Expanded card: title + active slot.
    Item {
        anchors.fill: parent
        anchors.margins: 12
        visible: island.expanded

        Column {
            id: header
            spacing: 2

            Row {
                spacing: 6
                Rectangle {
                    width: 6
                    height: 6
                    radius: 3
                    color: island.modeColor
                    anchors.verticalCenter: parent.verticalCenter
                }
                Text {
                    text: bridge.diTitle
                    color: Theme.text
                    font.family: Theme.fontFamily
                    font.pixelSize: 13
                    font.weight: Font.DemiBold
                }
            }
            Text {
                text: bridge.diSubtitle
                color: Theme.muted
                font.family: Theme.fontFamily
                font.pixelSize: 10
                width: 210
                wrapMode: Text.WordWrap
                maximumLineCount: 2
                elide: Text.ElideRight
            }
        }

        // Slot content on the right.
        Item {
            id: slot
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            width: 96
            height: 52
            visible: bridge.diSlot !== ""

            // Waveform for dictation.
            Row {
                id: listeningRow
                visible: bridge.diSlot === "listening"
                anchors.centerIn: parent
                spacing: 3
                Repeater {
                    model: 5
                    Rectangle {
                        width: 3
                        height: 8 + Math.abs(Math.sin(index * 1.7 + bridge.clapPulse))
                                * 14
                        radius: 2
                        color: "#22D3EE"
                        anchors.verticalCenter: parent.verticalCenter
                    }
                }
            }

            // Progress bar (volume, brightness, zoom).
            Item {
                visible: bridge.diSlot === "hud"
                anchors.centerIn: parent
                width: parent.width
                height: 10

                Rectangle {
                    anchors.fill: parent
                    radius: 5
                    color: Theme.faint
                }
                Rectangle {
                    width: parent.width * Math.max(0.02, bridge.hudValue)
                    height: parent.height
                    radius: 5
                    color: Theme.accentColor
                    Behavior on width { NumberAnimation { duration: 120 } }
                }
            }

            // Lock / power countdown.
            Text {
                visible: bridge.diSlot === "countdown"
                anchors.centerIn: parent
                text: Math.max(0, Math.ceil(bridge.countdownValue)) + "s"
                color: Theme.warning
                font.family: Theme.fontFamily
                font.pixelSize: 18
                font.weight: Font.Bold
            }

            // Clap pulse dots.
            Row {
                visible: bridge.diSlot === "clap"
                anchors.centerIn: parent
                spacing: 6
                Repeater {
                    model: 3
                    Rectangle {
                        width: 8
                        height: 8
                        radius: 4
                        color: index < (3 - Math.max(0, 3 - bridge.clapPulse))
                               ? Theme.accentColor : Theme.faint
                    }
                }
            }

            // Toast / tip / update glyphs.
            Text {
                visible: bridge.diSlot === "toast" || bridge.diSlot === "tip"
                         || bridge.diSlot === "update"
                anchors.centerIn: parent
                text: bridge.diSlot === "update" ? "⟳" : bridge.diSlot === "tip" ? "?" : "!"
                color: bridge.toastSeverity === "warning" ? Theme.warning
                       : bridge.toastSeverity === "error" ? Theme.danger
                       : Theme.accentColor
                font.family: Theme.fontFamily
                font.pixelSize: 22
                font.weight: Font.Bold
            }
        }
    }
}
