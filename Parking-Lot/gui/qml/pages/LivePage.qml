import QtQuick
import QtQuick.Layouts
import Parking
import Ui

RowLayout {
    id: page
    readonly property bool grid: !win.camera
    readonly property var now: grid ? app.totals : (app.cameras.find(c => c.name === win.camera) || app.totals)
    property int spot: 0              // the one with a card
    property var series: app.today(win.camera)
    property var rows: app.rows(win.camera)
    spacing: 0

    function load() { series = app.today(win.camera); rows = app.rows(win.camera) }
    Connections {
        target: win
        function onCameraChanged() { page.spot = 0; page.load() }
        function onFoundChanged() { if (win.found) page.spot = win.found }
    }
    Connections {
        target: app
        function onHistoryChanged() { page.load() }
        function onChanged() { page.rows = app.rows(win.camera) }
    }
    Component.onCompleted: if (win.found) spot = win.found
    Shortcut { sequence: "Esc"; enabled: page.spot; onActivated: page.spot = 0 }

    ColumnLayout {
        Layout.fillWidth: true
        Layout.fillHeight: true
        spacing: 0
        Head {
            title: page.grid ? "All cameras" : win.camera
            after: [
                Rectangle {
                    readonly property string state_: page.grid ? (app.running ? "live" : "off") : page.now.state
                    width: 7; height: 7; radius: 4; anchors.verticalCenter: parent.verticalCenter
                    color: state_ === "live" ? Theme.greenFill : state_ === "offline" ? Theme.amber : Theme.text3
                },
                Txt {
                    color: Theme.text3
                    text: {
                        if (!app.running) return app.busy ? "Stopping" : "Paused"
                        if (page.grid) return `${app.cameras.filter(c => c.state === "live").length} of ${app.cameras.length} live, ${app.clock}`
                        return { live: "Live, " + app.clock, offline: "Offline", waiting: "Connecting" }[page.now.state] || ""
                    }
                }
            ]
            Btn { icon: app.running ? "pause" : "play"; hint: app.running ? "Stop the cameras" : "Start the cameras"; enabled: !app.busy; onClicked: app.running ? app.pause() : app.start() }
            Segmented {
                visible: win.areas.length > 1
                options: [{ value: false, text: "Single" }, { value: true, text: "Grid" }]
                value: page.grid
                onPicked: grid => win.camera = grid ? "" : win.areas[0].name
            }
            Btn { visible: !page.grid; icon: "pen-line"; text: "Edit spaces"; onClicked: win.edit(win.camera) }
        }

        Item {
            id: stage
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.margins: 12
            Layout.bottomMargin: 0

            // One camera
            Item {
                id: single
                visible: !page.grid
                readonly property real ratio: view.ratio || 16 / 9
                width: Math.min(stage.width, stage.height * ratio)
                height: width / ratio
                anchors.horizontalCenter: parent.horizontalCenter
                Rectangle { anchors.fill: parent; radius: 10; color: Theme.side; border.color: Theme.faint; visible: !view.ratio }
                CameraView { id: view; anchors.fill: parent; frames: app.frames; camera: win.camera; selected: page.spot }
                MouseArea {
                    anchors.fill: parent
                    hoverEnabled: true
                    property int under: 0
                    enabled: view.ratio > 0
                    cursorShape: under ? Qt.PointingHandCursor : Qt.ArrowCursor
                    onPositionChanged: m => under = app.spotAt(win.camera, m.x / width, m.y / height)
                    onClicked: page.spot = under === page.spot ? 0 : under
                }
                Empty {
                    anchors.centerIn: parent
                    visible: !view.ratio
                    icon: page.now.state === "offline" ? "video-off" : "video"
                    title: !app.running ? "The cameras are paused" : page.now.state === "offline" ? "This camera is offline" : "Waiting for the first picture"
                    text: !app.running ? "Nothing is counted until you start them." : "This can take a moment. Is the address in the settings right?"
                    action: Btn { primary: true; text: "Start the cameras"; visible: !app.running && !app.busy; onClicked: app.start() }
                }
                Rectangle {   // the first time: nothing is drawn yet
                    anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 20 }
                    visible: view.ratio > 0 && page.now.total === 0
                    width: first.implicitWidth + 28; height: 46; radius: 12
                    color: Theme.panel; border.color: Theme.edge
                    Row {
                        id: first
                        anchors.centerIn: parent
                        spacing: 12
                        Txt { text: "Show the program where the parking spaces are."; anchors.verticalCenter: parent.verticalCenter }
                        Btn { primary: true; text: "Draw spaces"; onClicked: win.edit(win.camera) }
                    }
                }
                SpotCard {
                    id: card
                    spot: page.spot
                    readonly property var at: { view.ratio; page.spot; return app.frames.spotRect(win.camera, page.spot) }
                    visible: at.x !== undefined && !!info.space
                    x: at.x === undefined ? 0 : Math.max(8, Math.min(single.width - width - 8, (at.x + at.w / 2) * single.width - width / 2))
                    y: at.x === undefined ? 0 : at.y * single.height - height - 8 > 4 ? at.y * single.height - height - 8 : Math.min(single.height - height - 8, (at.y + at.h) * single.height + 8)
                }
            }

            // All cameras
            GridView {
                id: tiles
                visible: page.grid
                anchors.fill: parent
                anchors.rightMargin: -12
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                readonly property int columns: app.cameras.length < 2 ? 1 : app.cameras.length < 5 || width < 900 ? 2 : 3
                readonly property int lines: Math.ceil(app.cameras.length / columns)
                cellWidth: Math.floor(width / columns)
                // As high as the room allows, but never so low that a picture is a stripe.
                readonly property real tall: Math.max(cellWidth * 0.42, Math.min(cellWidth * 0.68 + 40, stage.height / Math.min(lines, 2)))
                cellHeight: Math.floor(tall)
                model: app.cameras
                delegate: Item {
                    id: tile
                    required property var modelData
                    width: tiles.cellWidth - 12
                    height: tiles.cellHeight
                    readonly property real room: height - 46
                    Item {
                        id: box
                        width: parent.width; height: tile.room
                        Rectangle { anchors.fill: parent; radius: 10; color: Theme.side; visible: !picture.ratio || !picture.near }
                        CameraView {
                            id: picture
                            readonly property real r: ratio || 1
                            readonly property bool near: Math.abs(r / (parent.width / Math.max(1, parent.height)) - 1) < 0.2
                            anchors.centerIn: parent
                            fill: near
                            width: near ? parent.width : Math.min(parent.width, parent.height * r)
                            height: near ? parent.height : width / r
                            radius: 8
                            frames: app.frames; camera: tile.modelData.name; names: false
                        }
                        Column {
                            anchors.centerIn: parent
                            spacing: 8
                            visible: !picture.ratio
                            Icon { anchors.horizontalCenter: parent.horizontalCenter; icon: tile.modelData.state === "offline" ? "video-off" : "video"; size: 20; color: Theme.text3 }
                            Txt { text: tile.modelData.state === "offline" ? "Offline" : app.running ? "Connecting" : "Paused"; color: Theme.text3 }
                        }
                        Rectangle {
                            id: gatePlate
                            readonly property var last: tile.modelData.gate ? app.latest.find(e => e.kind === "gate") : undefined
                            visible: !!last && picture.ratio > 0
                            anchors { right: picture.right; top: picture.top; margins: 12 }
                            width: seen.implicitWidth + 16; height: 40; radius: 10
                            color: Theme.panel; border.color: Theme.edge
                            Row { id: seen; anchors.centerIn: parent; spacing: 9
                                Plate { text: gatePlate.last ? gatePlate.last.plate : ""; size: 14 }
                                Txt { text: gatePlate.last ? gatePlate.last.time : ""; color: Theme.text3; anchors.verticalCenter: parent.verticalCenter } }
                        }
                    }
                    Txt { x: 4; y: tile.room + 9; text: tile.modelData.name; font.weight: Font.DemiBold; width: parent.width * 0.55 }
                    Row {
                        anchors { right: parent.right; rightMargin: 4 }
                        y: tile.room + 9
                        spacing: 4
                        visible: !tile.modelData.gate
                        Txt { text: tile.modelData.free + " free"; visible: tile.modelData.known; color: Theme.green; font.weight: Font.DemiBold }
                        Txt { text: tile.modelData.known ? "of " + tile.modelData.total : tile.modelData.state === "offline" ? "Offline" : tile.modelData.total + " spaces"; color: Theme.text3 }
                    }
                    MouseArea { anchors.fill: parent; enabled: !tile.modelData.gate; cursorShape: Qt.PointingHandCursor; onClicked: win.camera = tile.modelData.name }
                }
            }
        }

        Item {
            Layout.fillWidth: true
            Layout.preferredHeight: page.grid ? 142 : Math.max(142, Math.min(210, page.height * 0.23))
            Txt { x: 20; y: 16; text: "Cars today"; font.weight: Font.DemiBold }
            Txt { anchors { right: parent.right; rightMargin: 20 } y: 16; text: page.series.busiest; color: Theme.text3 }
            CarsChart { anchors { fill: parent; leftMargin: 20; rightMargin: 20; topMargin: 46; bottomMargin: 14 } series: page.series }
        }
    }

    Rectangle { Layout.fillHeight: true; implicitWidth: 1; color: Theme.faint }
    Rectangle {
        Layout.fillHeight: true
        Layout.preferredWidth: 304
        color: Theme.side
        topRightRadius: 11; bottomRightRadius: 11
        ColumnLayout {
            anchors.fill: parent
            spacing: 0
            Row {
                Layout.leftMargin: 18; Layout.topMargin: 16
                spacing: 11
                Txt {
                    text: page.now.known ? page.now.free : "-"
                    font.pixelSize: 54; font.weight: Font.Medium; font.letterSpacing: -2.4
                    color: !page.now.known ? Theme.text3 : page.now.free ? Theme.green : Theme.text
                    Accessible.role: Accessible.StaticText
                    Accessible.name: text + " free spaces"
                }
                Column {
                    anchors { bottom: parent.bottom; bottomMargin: 9 }
                    spacing: 1
                    Txt { text: page.now.free === 1 && page.now.known ? "free space" : "free spaces"; color: Theme.text2 }
                    Txt { text: page.now.known ? `${page.now.taken} of ${page.now.total} taken` : `${page.now.total} in total`; color: Theme.text3 }
                }
            }
            Txt { Layout.leftMargin: 18; Layout.topMargin: 2; visible: page.now.known && page.now.unknown > 0; text: `${page.now.unknown} cannot be seen right now`; color: Theme.amber; font.pixelSize: 12 }

            ListView {
                id: summary
                Layout.fillWidth: true
                Layout.margins: 18
                Layout.topMargin: 14
                Layout.preferredHeight: Math.min(contentHeight, page.height * 0.36)
                clip: true
                spacing: 12
                boundsBehavior: Flickable.StopAtBounds
                model: page.grid ? app.cameras.filter(c => !c.gate) : page.rows
                delegate: Column {
                    id: line
                    required property var modelData
                    width: ListView.view.width
                    spacing: 6
                    Item {
                        width: parent.width; height: 17
                        Txt { text: line.modelData.name; color: Theme.text2; width: parent.width - 60 }
                        Row { anchors.right: parent.right; spacing: 4; visible: line.modelData.known
                            Txt { text: line.modelData.free; font.weight: Font.DemiBold }
                            Txt { text: "free"; color: Theme.text3 } }
                    }
                    Rectangle {   // a camera: how much is free
                        visible: page.grid
                        width: parent.width; height: 6; radius: 3; color: Theme.line
                        Rectangle {
                            height: parent.height; radius: 3; color: Theme.greenFill
                            width: line.modelData.known && line.modelData.total ? parent.width * line.modelData.free / line.modelData.total : 0
                            Behavior on width { NumberAnimation { duration: 250; easing.type: Easing.OutCubic } }
                        }
                    }
                    Flow {        // a row: every space
                        id: cells
                        readonly property var spots: line.modelData.spots || []
                        readonly property real each: (width + 2) / Math.max(1, Math.min(spots.length, 30)) - 2.01
                        visible: !page.grid
                        width: parent.width
                        spacing: 2
                        Repeater {
                            model: cells.spots
                            Rectangle { required property string modelData; width: Math.min(cells.each, 40); height: 10; radius: 2.5; color: modelData === "free" ? Theme.greenFill : modelData === "unknown" ? "transparent" : Theme.line; border.width: modelData === "unknown" ? 1 : 0; border.color: Theme.line }
                        }
                    }
                }
            }
            Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.faint }
            Item {
                Layout.fillWidth: true; implicitHeight: 42
                Txt { x: 18; anchors.verticalCenter: parent.verticalCenter; text: "Latest"; font.weight: Font.DemiBold }
                Txt {
                    anchors { right: parent.right; rightMargin: 18; verticalCenter: parent.verticalCenter }
                    text: "See all"; color: all.containsMouse ? Theme.text : Theme.text3
                    MouseArea { id: all; anchors { fill: parent; margins: -6 } hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: win.showVehicle(0) }
                }
            }
            LatestList { camera: win.camera; Layout.fillWidth: true; Layout.fillHeight: true; onPicked: id => win.showVehicle(id) }
        }
    }
}
