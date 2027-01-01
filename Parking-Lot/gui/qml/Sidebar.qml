import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Parking
import Ui

Item {
    id: root
    required property var window
    signal search()

    component Entry: Rectangle {
        id: entry
        property string text
        property string icon
        property string note
        property bool on: false
        property bool quiet: false
        property alias extra: slot.data
        signal clicked()
        width: parent.width
        height: 30
        radius: 7
        color: on ? Theme.hover : mouse.containsMouse || activeFocus ? Theme.mix(Theme.canvas, Theme.hover, 0.55) : "transparent"
        activeFocusOnTab: true
        Accessible.role: Accessible.Button
        Accessible.name: text + (note ? ", " + note : "")
        Accessible.onPressAction: clicked()
        Keys.onReturnPressed: clicked()
        Keys.onSpacePressed: clicked()
        Icon { x: 10; anchors.verticalCenter: parent.verticalCenter; icon: entry.icon; visible: entry.icon; color: entry.on ? Theme.text : Theme.text3 }
        Item { id: slot; x: 7; anchors.verticalCenter: parent.verticalCenter; width: 26; height: 18 }
        Txt {
            anchors { left: parent.left; leftMargin: entry.icon ? 35 : 43; right: note.left; rightMargin: 6; verticalCenter: parent.verticalCenter }
            text: entry.text; font.weight: Font.Medium
            color: entry.on ? Theme.text : entry.quiet ? Theme.text3 : Theme.text2
        }
        Txt { id: note; anchors { right: parent.right; rightMargin: 9; verticalCenter: parent.verticalCenter } text: entry.note; font.pixelSize: 12; color: Theme.text3 }
        MouseArea { id: mouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: entry.clicked() }
    }

    ColumnLayout {
        anchors { fill: parent; margins: 10 }
        spacing: 1

        Row {
            Layout.leftMargin: 6; Layout.topMargin: 4; Layout.bottomMargin: 10
            spacing: 8
            Image { width: 24; height: 24; sourceSize: Qt.size(48, 48); source: iconFolder + "../logo-" + (Theme.dark ? "dark" : "light") + ".svg"; anchors.verticalCenter: parent.verticalCenter }
            Txt { text: "Parking Lot"; font.pixelSize: 14; font.weight: Font.DemiBold; anchors.verticalCenter: parent.verticalCenter }
        }
        Rectangle {
            Layout.fillWidth: true; Layout.bottomMargin: 13
            implicitHeight: 32
            radius: 8
            color: Theme.panel
            border.color: activeFocus ? Theme.text3 : Theme.edge
            activeFocusOnTab: true
            Accessible.role: Accessible.Button
            Accessible.name: "Find a plate"
            Keys.onReturnPressed: root.search()
            Icon { x: 10; anchors.verticalCenter: parent.verticalCenter; icon: "search"; size: 14; color: Theme.text3 }
            Txt { x: 33; anchors.verticalCenter: parent.verticalCenter; text: "Find a plate"; color: Theme.text3 }
            Key { anchors { right: parent.right; rightMargin: 7; verticalCenter: parent.verticalCenter } text: "Ctrl K" }
            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.search() }
        }

        Repeater {
            model: [["live", "Live", "scan-eye"], ["vehicles", "Vehicles", "car-front"], ["plan", "Plan", "map"],
                    ["reports", "Reports", "chart-no-axes-column"], ["alerts", "Alerts", "bell"]]
            Entry {
                required property var modelData
                Layout.fillWidth: true
                text: modelData[1]; icon: modelData[2]
                on: root.window.page === modelData[0]
                note: modelData[0] === "vehicles" ? (app.inside || "") : modelData[0] === "alerts" ? (app.openAlerts.length || "") : ""
                onClicked: root.window.go(modelData[0])
            }
        }

        Txt { text: "Cameras"; font.pixelSize: 12; font.weight: Font.Medium; color: Theme.text3; Layout.leftMargin: 9; Layout.topMargin: 20; Layout.bottomMargin: 5 }
        ListView {
            Layout.fillWidth: true
            Layout.preferredHeight: contentHeight
            Layout.maximumHeight: contentHeight
            Layout.fillHeight: true
            model: app.cameras
            spacing: 1
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: Scroll {}
            delegate: Entry {
                id: line
                required property var modelData
                width: ListView.view.width
                text: modelData.name
                on: root.window.page === "live" && root.window.camera === modelData.name
                note: modelData.state === "offline" ? "offline" : modelData.known ? modelData.free + " free" : ""
                onClicked: root.window.showCamera(modelData.gate ? "" : modelData.name)
                extra: [
                    Rectangle { anchors.fill: parent; radius: 4; color: Theme.hover; visible: !small.ratio
                        Icon { anchors.centerIn: parent; icon: line.modelData.state === "offline" ? "video-off" : "video"; size: 11; color: Theme.text3 } },
                    CameraView { id: small; anchors.fill: parent; radius: 4; frames: app.frames; camera: line.modelData.name; names: false }
                ]
            }
        }
        Entry { Layout.fillWidth: true; text: "Add camera"; icon: "plus"; quiet: true; onClicked: root.window.go("settings") }
        Item { Layout.fillHeight: true; Layout.minimumHeight: 10; Layout.preferredHeight: 1 }
        Entry { Layout.fillWidth: true; text: "Guidance sign"; icon: "signpost-big"; visible: app.signUrl; onClicked: app.openSign() }
        Entry { Layout.fillWidth: true; text: "Settings"; icon: "settings"; on: root.window.page === "settings"; onClicked: root.window.go("settings") }
    }
}
