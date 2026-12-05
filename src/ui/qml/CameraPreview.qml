import QtQuick
import "../styles"
import Gesturly 1.0

GlassSurface {
    id: preview

    visible: bridge.cameraPreview
    width: 220
    height: 165
    cornerRadius: 14
    fillColor: Qt.rgba(0.04, 0.05, 0.07, 0.55)
    opacity: 0.9
    z: 3000

    CameraPreviewItem {
        objectName: "cameraPreviewItem"
        anchors.fill: parent
        anchors.margins: 3
        debugMode: bridge.debugMode
    }

    MouseArea {
        anchors.fill: parent
        onClicked: bridge.triggerAction("toggle_camera_preview", null)
    }
}
