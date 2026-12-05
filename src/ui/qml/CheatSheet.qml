import QtQuick
import "../styles"

GlassSurface {
    id: sheet

    width: Math.min(900, parent ? parent.width * 0.8 : 900)
    height: 560
    cornerRadius: 24

    property var groups: [
        {
            title: "Cursor & clicks",
            items: [
                { glyph: "☝", name: "Point", detail: "Index finger only" },
                { glyph: "◉", name: "Click", detail: "Thumb + index pinch" },
                { glyph: "◉◉", name: "Right click", detail: "Two quick pinches" },
                { glyph: "✥", name: "Drag", detail: "Three-finger pinch, hold" }
            ]
        },
        {
            title: "Scroll & zoom",
            items: [
                { glyph: "✌", name: "Scroll", detail: "Peace sign, move up/down" },
                { glyph: "⊕", name: "Zoom", detail: "Five fingers clustered" },
                { glyph: "▣", name: "Screenshot", detail: "Three-finger sideways swipe" }
            ]
        },
        {
            title: "Windows & desktops",
            items: [
                { glyph: "✊", name: "Move window", detail: "Right fist, hold 0.3 s" },
                { glyph: "↔", name: "Switch desktop", detail: "Four fingers, sideways swipe" },
                { glyph: "↥", name: "Task view", detail: "Four fingers, swipe up" },
                { glyph: "✕", name: "Close window", detail: "Fist fling sideways" }
            ]
        },
        {
            title: "System",
            items: [
                { glyph: "⏻", name: "Sleep", detail: "Index to forehead, 1 s" },
                { glyph: "◎", name: "Eye mode", detail: "Radial menu → Eye mode" },
                { glyph: "◍", name: "Dictation", detail: "Double-tap an ear" },
                { glyph: "⇅", name: "Volume", detail: "Both hands pinch" }
            ]
        }
    ]

    Timer {
        interval: 10000
        running: true
        onTriggered: bridge.triggerAction("overlay_close", null)
    }

    Text {
        x: 32
        y: 26
        text: "Gesture cheat sheet"
        color: Theme.text
        font.family: Theme.fontFamily
        font.pixelSize: 22
        font.weight: Font.DemiBold
    }

    Text {
        anchors.right: parent.right
        anchors.rightMargin: 32
        y: 34
        text: "Auto-closes in 10 s · pinch or Esc"
        color: Theme.muted
        font.family: Theme.fontFamily
        font.pixelSize: 11
    }

    Grid {
        anchors.top: parent.top
        anchors.topMargin: 76
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.margins: 32
        columns: 2
        rowSpacing: 22
        columnSpacing: 24

        Repeater {
            model: sheet.groups
            delegate: Column {
                width: (sheet.width - 88) / 2
                spacing: 10

                Text {
                    text: modelData.title
                    color: Theme.accentColor
                    font.family: Theme.fontFamily
                    font.pixelSize: 12
                    font.weight: Font.DemiBold
                    font.letterSpacing: 0.6
                }

                Repeater {
                    model: modelData.items
                    delegate: Row {
                        spacing: 10
                        Rectangle {
                            width: 30
                            height: 30
                            radius: 9
                            color: Theme.faint
                            border.width: 1
                            border.color: Theme.rim
                            Text {
                                anchors.centerIn: parent
                                text: modelData.glyph
                                color: Theme.text
                                font.family: Theme.fontFamily
                                font.pixelSize: 15
                            }
                        }
                        Column {
                            Text {
                                text: modelData.name
                                color: Theme.text
                                font.family: Theme.fontFamily
                                font.pixelSize: 12
                            }
                            Text {
                                text: modelData.detail
                                color: Theme.muted
                                font.family: Theme.fontFamily
                                font.pixelSize: 10
                            }
                        }
                    }
                }
            }
        }
    }

    MouseArea {
        anchors.fill: parent
        z: -1
        onClicked: bridge.triggerAction("overlay_close", null)
    }
}
