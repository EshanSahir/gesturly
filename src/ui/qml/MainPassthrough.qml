import QtQuick
import "../styles"

Item {
    id: root
    width: 1920
    height: 1080

    Binding { target: Theme; property: "dark"; value: bridge.darkTheme }
    Binding { target: Theme; property: "mode"; value: bridge.themeMode }
    Binding { target: Theme; property: "accentName"; value: bridge.accent }

    CursorDot {
        objectName: "cursorDot"
        x: bridge.cursorX - width / 2
        y: bridge.cursorY - height / 2
    }

    DynamicIsland {
        id: island
        objectName: "dynamicIsland"

        x: {
            switch (bridge.diPosition) {
            case "top_left": return 16
            case "top_right": return root.width - width - 16
            case "bottom_center": return (root.width - width) / 2
            case "custom": return Math.max(0, Math.min(root.width - width, bridge.diAnchorX))
            default: return (root.width - width) / 2
            }
        }
        y: {
            switch (bridge.diPosition) {
            case "top_left": return 16
            case "top_right": return 16
            case "bottom_center": return root.height - height - 24
            case "custom": return Math.max(0, Math.min(root.height - height, bridge.diAnchorY))
            default: return 12
            }
        }
    }

    CameraPreview {
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.margins: 24
    }
}
