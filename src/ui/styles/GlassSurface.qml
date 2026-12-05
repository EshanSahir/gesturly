import QtQuick
import QtQuick.Effects

Item {
    id: surface

    property real cornerRadius: Theme.radius
    property color fillColor: Theme.glass
    property color rimColor: Theme.rim
    property bool shadow: true
    property real shadowOpacity: 0.35

    default property alias content: inner.data

    Rectangle {
        id: body
        anchors.fill: parent
        radius: surface.cornerRadius
        color: surface.fillColor
        border.width: 1
        border.color: surface.rimColor
        antialiasing: true
        // Layered effects need a GPU-backed scene graph. Under the software
        // backend (VMs, RDP) enabling the layer makes the whole surface
        // disappear, so fall back to the plain glass rectangle.
        layer.enabled: surface.shadow
                       && GraphicsInfo.api !== GraphicsInfo.Software
        layer.effect: MultiEffect {
            shadowEnabled: true
            shadowBlur: 0.45
            shadowVerticalOffset: 6
            shadowOpacity: surface.shadowOpacity
            shadowColor: "#000000"
        }

        // Specular gradient rim: bright at the top, fading to nothing.
        Rectangle {
            anchors.fill: parent
            anchors.margins: 1
            radius: Math.max(1, body.radius - 1)
            gradient: Gradient {
                GradientStop { position: 0.0; color: Qt.rgba(1, 1, 1, 0.14) }
                GradientStop { position: 0.45; color: Qt.rgba(1, 1, 1, 0.0) }
            }
        }

        Item {
            id: inner
            anchors.fill: parent
        }
    }
}
