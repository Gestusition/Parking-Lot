import QtQuick
import QtQuick.Controls

ListView {
    id: root
    signal picked(int id)
    property string camera
    model: camera ? app.latest.filter(e => !e.camera || e.camera === camera) : app.latest
    clip: true
    boundsBehavior: Flickable.StopAtBounds
    ScrollBar.vertical: Scroll {}
    Txt {
        visible: !root.count
        x: 18; y: 6; width: parent.width - 36
        text: "Cars show up here when they park, leave or pass the entrance."
        color: Theme.text3; wrapMode: Text.WordWrap; lineHeight: 1.25
    }
    delegate: Item {
        id: line
        required property var modelData
        width: ListView.view.width
        height: 50
        Rectangle { anchors { fill: parent; leftMargin: 8; rightMargin: 8 } radius: 8; color: Theme.hover; visible: mouse.containsMouse && line.modelData.kind !== "gate" }
        Thumb { id: thumb; x: 18; y: 8; source: line.modelData.photo; icon: line.modelData.kind === "out" ? "log-out" : line.modelData.kind === "gate" ? "camera" : "car-front"; opacity: line.modelData.kind === "out" ? 0.6 : 1 }
        Txt { id: time; anchors { right: parent.right; rightMargin: 18; verticalCenter: parent.verticalCenter } text: line.modelData.time; font.pixelSize: 12; color: Theme.text3 }
        Column {
            anchors { left: thumb.right; leftMargin: 12; right: time.left; rightMargin: 8; verticalCenter: parent.verticalCenter }
            spacing: 1
            Txt { width: parent.width; text: line.modelData.plate || (line.modelData.kind === "in" ? "No plate yet" : "Plate not read"); font.weight: Font.Medium; color: line.modelData.plate ? Theme.text : Theme.text2 }
            Txt { width: parent.width; text: line.modelData.text; font.pixelSize: 12; color: Theme.text3 }
        }
        MouseArea {
            id: mouse
            anchors.fill: parent
            hoverEnabled: true
            enabled: line.modelData.kind !== "gate"
            cursorShape: Qt.PointingHandCursor
            onClicked: root.picked(line.modelData.id)
        }
    }
}
