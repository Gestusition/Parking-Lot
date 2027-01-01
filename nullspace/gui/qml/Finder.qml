import QtQuick
import QtQuick.Controls
import Ui

// Ctrl+K: finds a car by a part of its plate.
Popup {
    id: root
    required property var window
    property var found: []
    readonly property var chosen: found[list.currentIndex]
    function look() { found = app.search(field.text); list.currentIndex = 0 }
    function use() {
        if (!chosen) return
        close()
        const spot = chosen.inside ? app.spot(chosen.spot) : {}
        if (spot.camera) window.showSpot(spot.camera, chosen.spot)
        else window.showVehicle(chosen.id)
    }
    x: (parent.width - width) / 2
    y: parent.height * 0.16
    width: 600
    height: 56 + (found.length ? list.contentHeight + 16 : field.text.trim() ? 60 : 0)
    padding: 0
    modal: true
    onAboutToShow: { field.text = ""; found = []; field.forceActiveFocus() }
    Overlay.modal: Rectangle { color: Theme.dark ? "#8c000000" : "#4d15151a" }
    background: Pop { radius: 12 }
    enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 90 } NumberAnimation { property: "scale"; from: 0.985; to: 1; duration: 110 } }
    exit: Transition { NumberAnimation { property: "opacity"; to: 0; duration: 70 } }
    contentItem: Item {
        Icon { x: 18; y: 20; icon: "search"; size: 16; color: Theme.text3 }
        TextField {
            id: field
            x: 46; width: parent.width - 110; height: 56
            placeholderText: "A part of the plate"
            placeholderTextColor: Theme.text3
            color: Theme.text
            font.pixelSize: 16
            background: null
            leftPadding: 0
            Accessible.name: "Find a plate"
            onTextChanged: root.look()
            Keys.onDownPressed: list.incrementCurrentIndex()
            Keys.onUpPressed: list.decrementCurrentIndex()
            Keys.onReturnPressed: root.use()
        }
        Key { anchors { right: parent.right; rightMargin: 16 } y: 19; text: "Esc" }
        Rectangle { y: 55; width: parent.width; height: 1; color: Theme.faint; visible: field.text.trim() }
        Txt { x: 18; y: 76; visible: field.text.trim() && !root.found.length; text: "No car with this plate in the history."; color: Theme.text3 }
        ListView {
            id: list
            x: 8; y: 64; width: parent.width - 16; height: contentHeight
            model: root.found
            interactive: false
            delegate: Item {
                id: line
                required property var modelData
                required property int index
                readonly property bool on: ListView.isCurrentItem
                readonly property bool heading: index === 0 || root.found[index - 1].inside !== modelData.inside
                width: ListView.view.width
                height: heading ? 72 : 46
                Txt { visible: line.heading; x: 10; y: 6; text: line.modelData.inside ? "Inside now" : "Left"; font.pixelSize: 12; color: Theme.text3 }
                Rectangle {
                y: line.heading ? 26 : 0
                width: parent.width; height: 46
                radius: 8
                color: line.on ? Theme.hover : "transparent"
                Thumb { x: 10; anchors.verticalCenter: parent.verticalCenter; width: 32; height: 32; source: line.modelData.photo }
                Txt { x: 56; width: 110; anchors.verticalCenter: parent.verticalCenter; text: line.modelData.plate; font.weight: Font.Medium }
                Txt { x: 172; width: 180; anchors.verticalCenter: parent.verticalCenter; text: line.modelData.place; color: Theme.text2 }
                Row {
                    anchors { right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter }
                    spacing: 8
                    Txt { text: line.on ? (line.modelData.inside ? "Show on camera" : "Show visit") : line.modelData.inside ? line.modelData.stay : "Left " + line.modelData.left; color: Theme.text3 }
                    Icon { icon: "corner-down-left"; size: 14; visible: line.on; anchors.verticalCenter: parent.verticalCenter }
                }
                MouseArea { anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onEntered: list.currentIndex = line.index; onClicked: root.use() }
                }
            }
        }
    }
}
