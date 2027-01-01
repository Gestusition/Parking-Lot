import QtQuick
import QtQuick.Effects

// The background of everything that floats.
Item {
    property real radius: 10
    property color fill: Theme.panel
    RectangularShadow {
        anchors.fill: parent
        offset.y: 8
        blur: 32
        spread: -2
        radius: parent.radius
        color: Theme.shadow
    }
    Rectangle { anchors.fill: parent; radius: parent.radius; color: parent.fill; border.color: Theme.edge }
}
