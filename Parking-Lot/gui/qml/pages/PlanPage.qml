import QtQuick
import QtQuick.Layouts
import Ui

RowLayout {
    id: page
    readonly property string area: win.camera || (win.areas.length ? win.areas[0].name : "")
    property string look: "state"
    property int spot: 0
    property var made: app.plan(area)
    property var info: app.spot(spot)
    spacing: 0
    function load() { made = app.plan(area); info = app.spot(spot) }
    onAreaChanged: { spot = 0; load() }
    onSpotChanged: info = app.spot(spot)
    Connections { target: app; function onChanged() { page.load() } function onHistoryChanged() { page.load() } }
    Shortcut { sequence: "Esc"; enabled: page.spot; onActivated: page.spot = 0 }

    ColumnLayout {
        Layout.fillWidth: true
        Layout.fillHeight: true
        spacing: 0
        Head {
            title: "Plan"
            after: Pick { visible: win.areas.length > 1; options: win.areaOptions.slice(1); value: page.area; onPicked: v => win.camera = v }
            Segmented { options: [{ value: "state", text: "Occupancy" }, { value: "stay", text: "Length of stay" }]; value: page.look; onPicked: v => page.look = v }
            Btn { icon: "pen-line"; text: "Edit spaces"; enabled: page.area; onClicked: win.edit(page.area) }
        }
        Rectangle {
            id: board
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.margins: 16
            radius: 12
            color: Theme.board
            readonly property real unit: Math.min((width - 64) / Math.max(page.made.width, 1), (height - 120) / Math.max(page.made.height, 1), 58)

            Item {
                id: ground
                anchors { centerIn: parent; verticalCenterOffset: -14 }
                width: page.made.width * board.unit
                height: page.made.height * board.unit
                Repeater {
                    model: page.made.roads
                    Row {      // the middle of the road
                        id: road
                        required property var modelData
                        y: modelData.y * board.unit
                        spacing: 14
                        Repeater { model: Math.max(0, Math.floor(ground.width / 32)); Rectangle { width: 18; height: 1.5; radius: 1; color: Theme.edge } }
                    }
                }
                Repeater {
                    model: page.made.bays
                    Item {
                        id: bay
                        required property var modelData
                        readonly property bool on: modelData.id === page.spot
                        readonly property bool free: modelData.state === "free"
                        readonly property bool taken: modelData.state === "taken"
                        // Length of stay: the longer, the darker.
                        readonly property color paint: modelData.long ? "#f0b452" : page.look === "stay" && taken
                            ? Theme.mix(Theme.board, Theme.text, 0.14 + 0.7 * Math.min(1, modelData.hours / 8)) : Theme.car
                        x: modelData.x * board.unit; y: modelData.y * board.unit
                        width: board.unit; height: 2.5 * board.unit
                        Rectangle { width: 1; height: parent.height; color: Theme.edge }
                        Rectangle { width: 1; height: parent.height; x: parent.width; color: Theme.edge }
                        Rectangle { width: parent.width; height: 1; color: Theme.edge; y: bay.modelData.up ? 0 : parent.height }
                        Rectangle {
                            anchors { fill: parent; margins: bay.on ? 1.5 : 3 }
                            radius: 7
                            visible: bay.free || bay.on || mouse.containsMouse || bay.modelData.state === "unknown"
                            color: bay.free ? Theme.greenSoft : bay.on ? Theme.panel : mouse.containsMouse ? Theme.hover : "transparent"
                            border.width: bay.on ? 2 : 1
                            border.color: bay.on ? Theme.text : bay.free ? Qt.alpha(Theme.greenFill, 0.38) : Theme.edge
                        }
                        Txt {
                            visible: !bay.taken && board.unit > 20
                            anchors.centerIn: parent
                            text: bay.modelData.label
                            font.pixelSize: Math.min(13, Math.max(9, board.unit * 0.3)); font.weight: Font.DemiBold
                            color: bay.free ? Theme.green : Theme.text3
                        }
                        Car { visible: bay.taken; width: parent.width * 0.6; height: parent.height * 0.74; x: parent.width * 0.2; y: bay.modelData.up ? parent.height * 0.2 : parent.height * 0.06; flip: !bay.modelData.up; paint: bay.paint; amber: bay.modelData.long }
                        Txt {
                            visible: bay.taken && board.unit > 26
                            anchors.horizontalCenter: parent.horizontalCenter
                            y: bay.modelData.up ? parent.height * 0.06 : parent.height * 0.94 - height
                            text: bay.modelData.label; font.pixelSize: Math.min(11, board.unit * 0.25); color: Theme.text3
                        }
                        MouseArea { id: mouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: page.spot = bay.on ? 0 : bay.modelData.id }
                    }
                }
            }
            Row {
                anchors { left: parent.left; bottom: parent.bottom; margins: 22 }
                spacing: 22
                visible: page.made.bays.length
                component Sign: Row { property color fill; property color edge: "transparent"; property string text; spacing: 8
                    Rectangle { width: 12; height: 12; radius: 4; color: parent.fill; border.color: parent.edge; anchors.verticalCenter: parent.verticalCenter }
                    Txt { text: parent.text; color: Theme.text2 } }
                Sign { fill: Theme.greenSoft; edge: Theme.greenFill; text: "Free" }
                Sign { fill: page.look === "stay" ? Theme.mix(Theme.board, Theme.text, 0.2) : Theme.car; text: page.look === "stay" ? "Just parked" : "Taken" }
                Sign { visible: page.look === "stay"; fill: Theme.mix(Theme.board, Theme.text, 0.84); text: "Almost " + (app.stayHours || 8) + " hours" }
                Sign { visible: app.stayHours > 0; fill: "#f0b452"; text: "Over " + app.stayHours + " hours" }
            }
            Empty {
                anchors.centerIn: parent
                visible: !page.made.bays.length
                icon: "map"; title: "No spaces yet"
                text: "Draw the parking spaces on the picture of the camera. The plan makes itself from them."
                action: Btn { primary: true; text: "Draw spaces"; enabled: page.area; onClicked: win.edit(page.area) }
            }
        }
    }

    Rectangle { Layout.fillHeight: true; implicitWidth: 1; color: Theme.faint; visible: side.visible }
    Rectangle {
        id: side
        readonly property var visit: page.info.visit && page.info.visit.id ? page.info.visit : null
        Layout.fillHeight: true
        Layout.preferredWidth: 304
        visible: !!page.info.space
        color: Theme.side
        topRightRadius: 11; bottomRightRadius: 11
        ColumnLayout {
            anchors.fill: parent
            spacing: 0
            Head { title: "Space " + (page.info.space || ""); Btn { icon: "x"; hint: "Close"; onClicked: page.spot = 0 } }
            Column {
                Layout.fillWidth: true; Layout.margins: 18; Layout.topMargin: 16
                spacing: 0
                Thumb { visible: !!side.visit; width: parent.width; height: 170; radius: 10; source: side.visit ? side.visit.photo : "" }
                Item { width: 1; height: 14; visible: !!side.visit }
                Plate { visible: !!side.visit && !!side.visit.plate; text: side.visit ? side.visit.plate : ""; size: 18 }
                Txt { visible: !side.visit || !side.visit.plate; text: side.visit ? "Plate not read" : page.info.state === "free" ? "Free" : page.info.state === "unknown" ? "Cannot be seen right now" : "Taken"; font.pixelSize: 16; font.weight: Font.DemiBold; color: page.info.state === "free" ? Theme.green : Theme.text }
                Item { width: 1; height: 10 }
                Fact { name: "Entered"; value: side.visit ? side.visit.entered : "" }
                Fact { name: "Stay"; value: side.visit ? side.visit.stay : "" }
                Fact { name: "Row"; value: page.info.row || "" }
            }
            Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.faint }
            Column {
                Layout.fillWidth: true; Layout.margins: 18
                spacing: 8
                Txt { text: "This space today"; font.weight: Font.DemiBold }
                Rectangle {
                    width: parent.width; height: 26; radius: 6; color: Theme.hover
                    Repeater {
                        model: page.info.day || []
                        Rectangle { required property var modelData; x: modelData.from * parent.width; width: Math.max(2, (modelData.to - modelData.from) * parent.width); height: 26; radius: Math.min(4, width / 2); color: modelData.now ? Theme.text : Qt.alpha(Theme.text3, 0.55) }
                    }
                }
                Item { width: parent.width; height: 14
                    Txt { text: "00:00"; font.pixelSize: 11; color: Theme.text3 }
                    Txt { anchors.horizontalCenter: parent.horizontalCenter; text: "12:00"; font.pixelSize: 11; color: Theme.text3 }
                    Txt { anchors.right: parent.right; text: "24:00"; font.pixelSize: 11; color: Theme.text3 } }
                Txt { width: parent.width; text: page.info.text || ""; color: Theme.text2; wrapMode: Text.WordWrap; lineHeight: 1.25 }
            }
            Item { Layout.fillHeight: true }
            Btn { Layout.fillWidth: true; Layout.margins: 16; implicitHeight: 32; icon: "scan-eye"; text: "Show on camera"; onClicked: win.showSpot(page.area, page.spot) }
        }
    }
}
