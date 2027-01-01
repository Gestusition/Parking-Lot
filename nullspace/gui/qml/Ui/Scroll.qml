import QtQuick
import QtQuick.Controls

ScrollBar {
    id: root
    policy: ScrollBar.AsNeeded
    padding: 2
    contentItem: Rectangle {
        implicitWidth: 6
        radius: 3
        color: Theme.text3
        opacity: root.size < 1 && (root.active || root.hovered) ? 0.5 : 0
        Behavior on opacity { NumberAnimation { duration: 150 } }
    }
}
