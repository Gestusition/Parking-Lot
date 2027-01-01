import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Ui

ApplicationWindow {
    id: win
    property string page: "live"
    property string camera: ""        // empty: all cameras
    property int vehicle: 0           // the visit that the vehicles page shows
    property int found: 0             // a spot that the live page points at
    readonly property alias shown: pages.item
    readonly property var areas: app.cameras.filter(c => !c.gate)
    readonly property var areaOptions: [{ value: "", text: "All areas" }].concat(areas.map(c => ({ value: c.name, text: c.name })))

    width: 1440
    height: 900
    minimumWidth: 1080
    minimumHeight: 680
    title: "Parking Lot"
    color: Theme.canvas
    Component.onCompleted: {
        if (areas.length === 1) camera = areas[0].name
        if (app.firstStart) page = "settings"
    }

    function go(name) { found = 0; page = name }
    function showCamera(name) { camera = name; go("live") }
    function showVehicle(id) { vehicle = id; go("vehicles") }
    function showSpot(cameraName, spot) { camera = cameraName; page = "live"; found = spot }
    function edit(name) { app.editor.open(name); go("edit") }

    Connections {
        target: app
        function onSettingsChanged() {
            if (win.areas.length === 1) win.camera = win.areas[0].name
            else if (win.camera && !win.areas.some(c => c.name === win.camera)) win.camera = ""
        }
        function onLostChanged() { if (app.lost.length) lost.open() }
    }

    Shortcut { sequences: ["Ctrl+K", StandardKey.Find]; onActivated: finder.open() }
    Repeater {
        model: ["live", "vehicles", "plan", "reports", "alerts"]
        Item {
            required property string modelData
            required property int index
            Shortcut { sequence: "Ctrl+" + (index + 1); onActivated: if (win.page !== "edit") win.go(modelData) }
        }
    }

    RowLayout {
        anchors.fill: parent
        spacing: 0

        Sidebar { Layout.preferredWidth: 232; Layout.fillHeight: true; window: win; onSearch: finder.open() }

        Item {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Rectangle {
                id: panel
                anchors { fill: parent; topMargin: 10; rightMargin: 10; bottomMargin: 10 }
                radius: 12
                color: Theme.panel
                border.color: Theme.line
                ColumnLayout {
                    anchors { fill: parent; margins: 1 }
                    spacing: 0
                    Banner { Layout.fillWidth: true }
                    Loader {
                        id: pages
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        source: "pages/" + win.page.charAt(0).toUpperCase() + win.page.slice(1) + "Page.qml"
                        onLoaded: fade.restart()
                        NumberAnimation { id: fade; target: pages.item; property: "opacity"; from: 0; to: 1; duration: 110 }
                    }
                }
            }
        }
    }

    Finder { id: finder; window: win }
    Toast { id: toast; anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 28 } }
    function tell(text) { toast.show(text) }
    LostSpots { id: lost; anchors.centerIn: parent }
}
