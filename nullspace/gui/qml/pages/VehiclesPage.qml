import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import Ui

RowLayout {
    id: page
    property string which: "inside"
    property string area: ""
    property var visits: []
    property var info: ({})
    spacing: 0

    function load() {
        const fresh = app.vehicles(which, area, search.text)
        if (JSON.stringify(fresh) === JSON.stringify(visits)) return
        const at = list.contentY       // the list must not jump every minute
        visits = fresh
        list.contentY = Math.min(at, Math.max(0, list.contentHeight - list.height))
    }
    function show(id) { win.vehicle = id; info = id ? app.vehicle(id) : {} }
    function step(by) {
        const i = visits.findIndex(v => v.id === win.vehicle) + by
        if (i >= 0 && i < visits.length) { show(visits[i].id); list.positionViewAtIndex(i, ListView.Contain) }
    }
    Component.onCompleted: {
        if (win.vehicle) { show(win.vehicle); if (info.id && !info.inside) which = "left" }
        load()
        if (!info.id && visits.length) show(visits[0].id)
        else { const i = visits.findIndex(v => v.id === win.vehicle); if (i >= 0) list.positionViewAtIndex(i, ListView.Center) }
    }
    onWhichChanged: load()
    onAreaChanged: load()
    Connections {
        target: app
        function onHistoryChanged() { page.load(); if (win.vehicle) page.info = app.vehicle(win.vehicle) }
    }
    Shortcut { sequence: "Down"; enabled: !search.activeFocus; onActivated: page.step(1) }
    Shortcut { sequence: "Up"; enabled: !search.activeFocus; onActivated: page.step(-1) }

    ColumnLayout {
        Layout.fillWidth: true
        Layout.fillHeight: true
        spacing: 0
        Head {
            title: "Vehicles"
            after: Pick { visible: win.areas.length > 1; options: win.areaOptions; value: page.area; onPicked: v => page.area = v }
            Field { id: search; visible: page.width > 1000; width: 150; implicitHeight: 28; placeholderText: "Plate"; onTextChanged: page.load(); Accessible.name: "Filter by plate" }
            Segmented {
                options: [{ value: "inside", text: "Inside " + app.inside }, { value: "left", text: "Left" }, { value: "all", text: "All" }]
                value: page.which
                onPicked: v => page.which = v
            }
            Btn { icon: "download"; text: "Export"; enabled: page.visits.length; onClicked: file.open() }
        }
        Item {
            id: heads
            Layout.fillWidth: true
            implicitHeight: 34
            readonly property real wide: page.width - 420
            Repeater {
                model: [["Plate", 70], ["Space", 210], ["In", 350], ["Stay", 450]]
                Row {
                    required property var modelData
                    x: modelData[1]; anchors.verticalCenter: parent.verticalCenter; spacing: 4
                    readonly property bool sorted: page.which === "inside" ? modelData[0] === "Stay" : false
                    Txt { text: parent.modelData[0]; font.pixelSize: 12; color: parent.sorted ? Theme.text : Theme.text3 }
                    Icon { icon: "arrow-down"; size: 12; visible: parent.sorted; color: Theme.text; anchors.verticalCenter: parent.verticalCenter }
                }
            }
            Rectangle { width: parent.width; height: 1; anchors.bottom: parent.bottom; color: Theme.faint }
        }
        ListView {
            id: list
            readonly property real longest: Math.max(60, ...page.visits.map(v => v.minutes))
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            model: page.visits
            topMargin: 6; bottomMargin: 6
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: Scroll {}
            delegate: Item {
                id: line
                required property var modelData
                readonly property bool on: modelData.id === win.vehicle
                width: ListView.view.width
                height: 54
                Rectangle { anchors { fill: parent; leftMargin: 8; rightMargin: 8 } radius: 8; color: line.on ? Theme.hover : mouse.containsMouse ? Theme.soft : "transparent" }
                Thumb { x: 20; anchors.verticalCenter: parent.verticalCenter; width: 36; height: 36; source: line.modelData.photo }
                Txt { x: 70; width: 132; anchors.verticalCenter: parent.verticalCenter; text: line.modelData.plate || "Not read"; font.pixelSize: 14; font.weight: line.modelData.plate ? Font.DemiBold : Font.Normal; color: line.modelData.plate ? Theme.text : Theme.text3 }
                Txt { x: 210; width: 132; anchors.verticalCenter: parent.verticalCenter; text: page.area || win.areas.length < 2 ? line.modelData.space : line.modelData.place; color: Theme.text2 }
                Txt { x: 350; width: 94; anchors.verticalCenter: parent.verticalCenter; text: line.modelData.entered; color: Theme.text2 }
                Txt { x: 450; width: 84; anchors.verticalCenter: parent.verticalCenter; text: line.modelData.stay; color: line.modelData.long && line.width <= 640 ? Theme.amber : Theme.text2 }
                Rectangle {
                    x: 540; anchors.verticalCenter: parent.verticalCenter
                    readonly property real room: Math.max(0, Math.min(130, line.width - 540 - 110))
                    visible: room > 30
                    width: Math.max(4, room * Math.min(1, line.modelData.minutes / list.longest)); height: 4; radius: 2
                    color: line.modelData.long ? Theme.amber : Theme.text3
                    opacity: line.modelData.long ? 1 : 0.45
                }
                Tag { anchors { right: parent.right; rightMargin: 20; verticalCenter: parent.verticalCenter } visible: (line.modelData.long || line.modelData.check) && line.width > 640; text: line.modelData.check ? "Check plate" : "Long stay" }
                MouseArea { id: mouse; anchors.fill: parent; hoverEnabled: true; onClicked: page.show(line.modelData.id) }
            }
            Empty {
                anchors.centerIn: parent
                visible: !list.count
                icon: "car-front"
                title: search.text ? "No car with this plate" : page.which === "inside" ? "No cars inside" : "No visits yet"
                text: search.text ? "Look under All, or check the spelling." : page.which === "inside" ? "Cars show up here a few seconds after they park." : "Every visit stays here after the car has left."
            }
        }
    }

    Rectangle { Layout.fillHeight: true; implicitWidth: 1; color: Theme.faint }
    Rectangle {
        id: side
        Layout.fillHeight: true
        Layout.preferredWidth: Math.min(420, page.width * 0.36)
        color: Theme.side
        topRightRadius: 11; bottomRightRadius: 11
        readonly property bool any: !!page.info.id
        ColumnLayout {
            anchors.fill: parent
            spacing: 0
            visible: side.any
            Head {
                note: page.info.place || ""
                Btn { icon: "chevron-up"; hint: "Previous"; onClicked: page.step(-1) }
                Btn { icon: "chevron-down"; hint: "Next"; onClicked: page.step(1) }
            }
            Flickable {
                Layout.fillWidth: true
                Layout.fillHeight: true
                contentHeight: body.height + 20
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: Scroll {}
                Column {
                    id: body
                    x: 18; width: parent.width - 36
                    topPadding: 16
                    Thumb { width: parent.width; height: Math.min(260, width * 0.62); radius: 10; source: page.info.photo || "" }
                    Item { width: 1; height: 16 }
                    Item {
                        width: parent.width; height: 38
                        Plate { visible: !!page.info.plate; text: page.info.plate || ""; size: 22; anchors.verticalCenter: parent.verticalCenter }
                        Txt { visible: !page.info.plate; text: "Plate not read"; font.pixelSize: 16; font.weight: Font.DemiBold; anchors.verticalCenter: parent.verticalCenter }
                        Btn { anchors { right: parent.right; verticalCenter: parent.verticalCenter } icon: "pen-line"; text: page.info.plate ? "Correct" : "Enter plate"; onClicked: input.ask(page.info.id, page.info.plate) }
                    }
                    Item { width: 1; height: 10 }
                    Fact { name: "Entered"; value: page.info.entered || "" }
                    Fact { name: "Left"; value: page.info.left || "" }
                    Fact { name: "Stay"; value: page.info.stay || "" }
                    Fact { name: "Plate reading"; value: page.info.confidence || "" }
                    Fact { name: "Earlier visits"; value: page.info.visits || "" }
                    Item { width: 1; height: 14 }
                    Rectangle { x: -18; width: parent.width + 36; height: 1; color: Theme.faint }
                    Item { width: 1; height: 16 }
                    Txt { text: "What happened"; font.weight: Font.DemiBold }
                    Item { width: 1; height: 6 }
                    Repeater {
                        model: page.info.story || []
                        Item {
                            id: event
                            required property var modelData
                            required property int index
                            readonly property bool last: index === page.info.story.length - 1
                            width: body.width; height: 34
                            Txt { width: 84; anchors.verticalCenter: parent.verticalCenter; text: event.modelData.time; color: Theme.text3; font.pixelSize: event.modelData.time.length > 6 ? 12 : 13 }
                            Rectangle { x: 92; anchors.verticalCenter: parent.verticalCenter; width: 9; height: 9; radius: 5; color: event.last ? Theme.text : "transparent"; border.width: event.last ? 0 : 1.5; border.color: Theme.text3 }
                            Rectangle { x: 96; y: 24; width: 1; height: 20; color: Theme.edge; visible: !event.last }
                            Txt { x: 114; width: parent.width - 114; anchors.verticalCenter: parent.verticalCenter; text: event.modelData.text; color: event.last ? Theme.text : Theme.text2 }
                        }
                    }
                }
            }
            Btn {
                Layout.fillWidth: true; Layout.margins: 16
                visible: !!page.info.inside
                implicitHeight: 32
                icon: "scan-eye"; text: "Show on camera"
                onClicked: { const s = app.spot(page.info.spot); if (s.camera) win.showSpot(s.camera, page.info.spot) }
            }
        }
        Empty { anchors.centerIn: parent; visible: !side.any; icon: "car-front"; title: "No car chosen"; text: "Choose one in the list to see its picture and its visits." }
    }

    PlateInput { id: input; parent: Overlay.overlay; anchors.centerIn: parent; onSaved: page.info = app.vehicle(win.vehicle) }
    FileDialog {
        id: file
        fileMode: FileDialog.SaveFile
        defaultSuffix: "csv"
        nameFilters: ["CSV (*.csv)"]
        onAccepted: { const problem = app.exportVehicles(selectedFile, page.which, page.area, search.text); win.tell(problem || "Saved") }
    }
}
