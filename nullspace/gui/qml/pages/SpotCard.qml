import QtQuick
import Ui

// What is in the spot that was clicked.
Item {
    id: root
    property int spot: 0
    property var info: app.spot(spot)
    readonly property var visit: info.visit && info.visit.id ? info.visit : null
    Connections { target: app; function onHistoryChanged() { root.info = app.spot(root.spot) } function onChanged() { root.info = app.spot(root.spot) } }
    onSpotChanged: info = app.spot(spot)
    width: visit ? Math.max(226, words.implicitWidth + 94) : words.implicitWidth + 28
    height: visit ? 84 : 52
    Pop { anchors.fill: parent; radius: 12 }
    Thumb { visible: !!root.visit; x: 10; y: 10; width: 52; height: 64; source: root.visit ? root.visit.photo : "" }
    Column {
        id: words
        x: root.visit ? 74 : 14
        anchors.verticalCenter: parent.verticalCenter
        spacing: 2
        Txt { text: root.visit ? root.visit.plate || "Plate not read yet" : "Space " + (root.info.space || ""); font.pixelSize: 14; font.weight: Font.DemiBold }
        Txt { text: root.visit ? "Space " + root.info.space : { free: "Free", taken: "Taken", unknown: "Cannot be seen right now" }[root.info.state] || ""; color: root.info.state === "free" && !root.visit ? Theme.green : Theme.text2 }
        Txt { visible: !!root.visit; text: root.visit ? `In at ${root.visit.entered}, ${root.visit.stay}` : ""; color: root.visit && root.visit.long ? Theme.amber : Theme.text3 }
    }
    MouseArea { anchors.fill: parent; cursorShape: root.visit ? Qt.PointingHandCursor : Qt.ArrowCursor; onClicked: if (root.visit) win.showVehicle(root.visit.id) }
}
