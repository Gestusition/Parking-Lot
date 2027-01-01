import QtQuick
import QtQuick.Controls
import Ui

// Spaces of a renamed or removed camera cannot be seen any more. Asks what to do with them.
Popup {
    id: root
    readonly property var first: app.lost[0]
    width: 420
    padding: 20
    modal: true
    closePolicy: Popup.CloseOnEscape
    Overlay.modal: Rectangle { color: Theme.dark ? "#8c000000" : "#4d15151a" }
    background: Pop { radius: 12 }
    function decide(camera) { app.moveSpots(first.name, camera); if (!app.lost.length) close() }
    contentItem: Column {
        spacing: 8
        Txt { text: root.first ? `The camera "${root.first.name}" is gone` : ""; font.pixelSize: 15; font.weight: Font.DemiBold; width: parent.width }
        Txt { width: parent.width; wrapMode: Text.WordWrap; lineHeight: 1.25; color: Theme.text2
            text: root.first ? `${root.first.count} spaces are drawn on it. If you only gave it a new name, move them there.` : "" }
        Item { width: 1; height: 4 }
        Repeater {
            model: app.cameras.filter(c => !c.gate)
            Btn { required property var modelData; width: parent.width; implicitHeight: 34; text: `Move them to ${modelData.name}`; onClicked: root.decide(modelData.name) }
        }
        Btn { width: parent.width; implicitHeight: 34; text: "Delete these spaces"; danger: true; onClicked: root.decide("") }
        Btn { width: parent.width; implicitHeight: 34; text: "Keep them for later"; flat: true; onClicked: root.close() }
    }
}
