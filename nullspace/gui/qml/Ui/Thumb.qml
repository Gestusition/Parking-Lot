import QtQuick
import Parking

// The picture of a vehicle, or an icon when there is none.
Item {
    id: root
    property url source
    property string icon: "car-front"
    property real radius: 6
    implicitWidth: 34
    implicitHeight: 34
    Rectangle {
        anchors.fill: parent
        radius: root.radius
        color: Theme.hover
        visible: !photo.found
        Icon { anchors.centerIn: parent; icon: root.icon; size: Math.min(20, Math.max(14, root.height * 0.3)); color: Theme.text3 }
    }
    Photo { id: photo; anchors.fill: parent; source: root.source; radius: root.radius }
}
