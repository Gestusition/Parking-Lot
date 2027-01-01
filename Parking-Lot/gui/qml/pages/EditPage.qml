import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Parking
import Ui

RowLayout {
    id: page
    readonly property var ed: app.editor
    readonly property var item: ed.item
    spacing: 0
    function leave() { win.camera = ed.camera; win.go("live") }
    function save() { if (ed.save()) { app.spotsChanged(); leave(); win.tell("Spaces saved") } }
    Shortcut { sequences: [StandardKey.Undo]; onActivated: page.ed.undo() }
    Shortcut { sequences: [StandardKey.Redo, "Ctrl+Y"]; onActivated: page.ed.redo() }
    Shortcut { sequence: "Delete"; onActivated: page.ed.remove() }
    Shortcut { sequences: [StandardKey.Save]; onActivated: page.save() }
    Shortcut { sequence: "Esc"; onActivated: page.ed.clicks ? page.ed.setTool(page.ed.tool) : page.ed.tool !== "select" ? page.ed.setTool("select") : page.ed.choose(-1) }

    ColumnLayout {
        Layout.fillWidth: true
        Layout.fillHeight: true
        spacing: 0
        Head {
            before: Btn { icon: "arrow-left"; flat: true; hint: "Back"; onClicked: page.ed.dirty ? sure.open() : page.leave() }
            title: "Edit spaces"
            note: page.ed.camera
            Btn { text: "Cancel"; onClicked: page.ed.dirty ? sure.open() : page.leave() }
            Btn { text: "Save"; primary: true; enabled: page.ed.dirty; onClicked: page.save() }
        }
        Rectangle {
            id: board
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.margins: 12
            radius: 10
            color: Theme.board
            Item {
                id: picture
                readonly property real ratio: view.ratio || 16 / 9
                readonly property real roomY: board.height - 100
                width: Math.min(board.width - 32, roomY * ratio)
                height: width / ratio
                x: (board.width - width) / 2
                y: Math.max(16, (roomY + 16 - height) / 2)
                CameraView { id: view; anchors.fill: parent; radius: 8; frames: app.frames; camera: page.ed.camera; editor: page.ed }
                MouseArea {
                    id: pointer
                    anchors.fill: parent
                    enabled: view.ratio > 0
                    hoverEnabled: true
                    cursorShape: page.ed.tool === "select" ? Qt.ArrowCursor : Qt.CrossCursor
                    onPressed: m => page.ed.click(m.x / width, m.y / height, picture.ratio)
                }
                // From the last corner to the pointer
                Rectangle {
                    readonly property var last: page.ed.clicks ? page.ed.corners[page.ed.corners.length - 1] : null
                    visible: !!last && pointer.containsMouse
                    x: last ? last.x * picture.width : 0
                    y: last ? last.y * picture.height - 1 : 0
                    height: 1.5; color: "#b3ffffff"; transformOrigin: Item.Left; antialiasing: true
                    width: last ? Math.hypot(pointer.mouseX - x, pointer.mouseY - y) : 0
                    rotation: last ? Math.atan2(pointer.mouseY - y, pointer.mouseX - x) * 180 / Math.PI : 0
                }
                Repeater {
                    model: page.ed.corners.length
                    Rectangle {
                        id: handle
                        required property int index
                        readonly property var at: page.ed.corners[index] || { x: 0, y: 0 }
                        width: grip.containsMouse || grip.pressed ? 16 : 12; height: width; radius: width / 2
                        x: at.x * picture.width - width / 2; y: at.y * picture.height - height / 2
                        color: "#ffffff"; border.width: 2.5; border.color: "#111114"
                        MouseArea {
                            id: grip
                            anchors { fill: parent; margins: -8 }
                            enabled: !page.ed.clicks
                            hoverEnabled: true
                            cursorShape: Qt.SizeAllCursor
                            preventStealing: true
                            onPositionChanged: m => {
                                if (!pressed) return
                                const p = mapToItem(picture, m.x, m.y)
                                page.ed.moveCorner(handle.index, p.x / picture.width, p.y / picture.height)
                            }
                            onReleased: page.ed.dropCorner()
                        }
                    }
                }
            }
            Empty { anchors.centerIn: picture; visible: !view.ratio; icon: "video"; title: "No picture yet"; text: app.running ? "The camera has to deliver a picture first." : "Start the cameras to get a picture to draw on."
                action: Btn { primary: true; text: "Start the cameras"; visible: !app.running && !app.busy; onClicked: app.start() } }

            Txt {
                anchors { horizontalCenter: parent.horizontalCenter; bottom: bar.top; bottomMargin: 9 }
                text: page.ed.problem || (page.ed.tool === "select" ? "" : `Click corner ${page.ed.clicks + 1} of 4 ${page.ed.tool === "row" ? "of the whole row" : "of the space"}`)
                color: page.ed.problem ? Theme.red : Theme.text2
            }
            Item {
                id: bar
                anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 16 }
                width: tools.width + 10; height: 44
                Pop { anchors.fill: parent; radius: 12 }
                Row {
                    id: tools
                    x: 5; y: 5; spacing: 2
                    component Tool: Rectangle {
                        property string icon
                        property string text
                        property bool on: false
                        property string hint
                        signal clicked()
                        width: text ? inner.implicitWidth + 24 : 34; height: 34; radius: 8
                        opacity: enabled ? 1 : 0.4
                        color: on ? Theme.button : over.containsMouse ? Theme.hover : "transparent"
                        Accessible.role: Accessible.Button; Accessible.name: text || hint
                        Row { id: inner; anchors.centerIn: parent; spacing: 8
                            Icon { icon: parent.parent.icon; color: parent.parent.on ? Theme.buttonInk : Theme.text2; anchors.verticalCenter: parent.verticalCenter }
                            Txt { text: parent.parent.text; visible: text; font.weight: Font.Medium; color: parent.parent.on ? Theme.buttonInk : Theme.text2 } }
                        MouseArea { id: over; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: parent.clicked() }
                        Hint { text: parent.hint; show: over.containsMouse && !!parent.hint }
                    }
                    Tool { icon: "mouse-pointer-2"; text: "Select"; on: page.ed.tool === "select"; onClicked: page.ed.setTool("select") }
                    Tool { icon: "rows-3"; text: "Draw row"; on: page.ed.tool === "row"; onClicked: page.ed.setTool("row") }
                    Tool { icon: "square"; text: "Single space"; on: page.ed.tool === "single"; onClicked: page.ed.setTool("single") }
                    Item { width: 11; height: 34; Rectangle { x: 5; y: 7; width: 1; height: 20; color: Theme.edge } }
                    Tool { icon: "undo-2"; hint: "Undo, Ctrl+Z"; enabled: page.ed.canUndo || page.ed.clicks; onClicked: page.ed.undo() }
                    Tool { icon: "redo-2"; hint: "Redo, Ctrl+Y"; enabled: page.ed.canRedo; onClicked: page.ed.redo() }
                }
            }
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
            component Line: Item { property string name; default property alias control: slot.data; width: parent.width; height: 42
                Txt { text: parent.name; color: Theme.text2; anchors.verticalCenter: parent.verticalCenter }
                Item { id: slot; anchors { right: parent.right; verticalCenter: parent.verticalCenter } width: childrenRect.width; height: childrenRect.height } }

            Column {        // the chosen row
                Layout.fillWidth: true; Layout.margins: 18
                visible: page.item.kind === "row"
                Item { width: parent.width; height: 28
                    Txt { text: "Row " + page.item.name; font.pixelSize: 14; font.weight: Font.DemiBold; anchors.verticalCenter: parent.verticalCenter }
                    Btn { anchors.right: parent.right; icon: "trash-2"; flat: true; hint: "Delete, Del"; onClicked: page.ed.remove() } }
                Item { width: 1; height: 6 }
                Line { name: "Spaces"; Stepper { from: 1; to: 200; value: page.item.count || 1; onEdited: v => page.ed.change("count", v) } }
                Line { name: "First number"; Stepper { from: 0; to: 99999; value: page.item.first || 0; onEdited: v => page.ed.change("first", v) } }
                Line { name: "Numbers go"; Segmented { options: [{ value: 1, text: "Up" }, { value: -1, text: "Down" }]; value: page.item.step; onPicked: v => page.ed.change("step", v) } }
                Txt { width: parent.width; topPadding: 8; text: "Drag the four corners. The lines in between follow on their own."; color: Theme.text3; wrapMode: Text.WordWrap; lineHeight: 1.25; font.pixelSize: 12 }
            }
            Column {        // the chosen single space
                Layout.fillWidth: true; Layout.margins: 18
                visible: page.item.kind === "single"
                Item { width: parent.width; height: 28
                    Txt { text: "Space " + page.item.name; font.pixelSize: 14; font.weight: Font.DemiBold; anchors.verticalCenter: parent.verticalCenter }
                    Btn { anchors.right: parent.right; icon: "trash-2"; flat: true; hint: "Delete, Del"; onClicked: page.ed.remove() } }
                Item { width: 1; height: 6 }
                Line { name: "Number"; visible: !page.item.shared
                    Field { width: 104; text: page.item.name || ""; horizontalAlignment: Text.AlignHCenter; maximumLength: 12; onEditingFinished: page.ed.change("name", text) } }
                Txt { visible: (page.item.others || []).length; text: "The same as on another camera"; color: Theme.text2; topPadding: 8; bottomPadding: 6 }
                Pick { visible: (page.item.others || []).length; wide: true; width: parent.width
                    options: [{ value: 0, text: "No, a space of its own" }].concat((page.item.others || []).map(o => ({ value: o.id, text: o.label })))
                    value: { const s = (page.item.others || []).find(o => page.item.shared && o.label.startsWith(page.item.name + " (")); return s ? s.id : 0 }
                    onPicked: v => page.ed.sameAs(v) }
                Txt { visible: (page.item.others || []).length; width: parent.width; topPadding: 8; text: "Two cameras can watch one space, for example when a pillar hides it. It is taken when either of them sees a car."; color: Theme.text3; wrapMode: Text.WordWrap; lineHeight: 1.25; font.pixelSize: 12 }
            }
            Column {        // nothing is chosen
                Layout.fillWidth: true; Layout.margins: 18
                visible: !page.item.kind
                spacing: 6
                Txt { text: page.ed.tool === "select" ? "Nothing selected" : page.ed.tool === "row" ? "Draw a row" : "Draw a space"; font.pixelSize: 14; font.weight: Font.DemiBold }
                Txt { width: parent.width; color: Theme.text2; wrapMode: Text.WordWrap; lineHeight: 1.3
                    text: page.ed.tool === "select" ? "Click a row on the picture, or draw a new one." : page.ed.tool === "row"
                        ? "Click the four corners of a whole row of parking spaces. Mark where the cars stand, not only the lines on the ground. Then set how many spaces it has."
                        : "Click the four corners of one parking space, where the body of the car is." }
            }
            Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.faint }
            Txt { Layout.margins: 18; Layout.bottomMargin: 8; Layout.topMargin: 16; text: "On this camera"; font.weight: Font.DemiBold }
            ListView {
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                model: page.ed.list
                ScrollBar.vertical: Scroll {}
                delegate: Item {
                    id: line
                    required property var modelData
                    width: ListView.view.width; height: 36
                    Rectangle { anchors { fill: parent; leftMargin: 10; rightMargin: 10 } radius: 7; color: page.ed.chosen === line.modelData.index ? Theme.hover : over.containsMouse ? Theme.mix(Theme.side, Theme.hover, 0.5) : "transparent" }
                    Txt { x: 18; width: 90; anchors.verticalCenter: parent.verticalCenter; text: (line.modelData.kind === "row" ? "Row " : "Space ") + line.modelData.name; font.weight: Font.Medium }
                    Txt { x: 82; anchors.verticalCenter: parent.verticalCenter; text: line.modelData.numbers; color: Theme.text3 }
                    Txt { anchors { right: parent.right; rightMargin: 18; verticalCenter: parent.verticalCenter } visible: line.modelData.kind === "row"; text: line.modelData.count + (line.modelData.count === 1 ? " space" : " spaces"); color: Theme.text2 }
                    MouseArea { id: over; anchors.fill: parent; hoverEnabled: true; onClicked: page.ed.choose(line.modelData.index) }
                }
            }
            Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.faint; visible: page.ed.check }
            Txt { Layout.fillWidth: true; Layout.margins: 18; visible: page.ed.check; text: page.ed.check; color: Theme.text2; wrapMode: Text.WordWrap; lineHeight: 1.25 }
        }
    }

    Popup {
        id: sure
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: 340; padding: 20; modal: true
        Overlay.modal: Rectangle { color: Theme.dark ? "#8c000000" : "#4d15151a" }
        background: Pop { radius: 12 }
        contentItem: Column {
            spacing: 8
            Txt { text: "Leave without saving?"; font.pixelSize: 15; font.weight: Font.DemiBold }
            Txt { width: parent.width; text: "What you drew since the last save is lost."; color: Theme.text2; wrapMode: Text.WordWrap }
            Item { width: 1; height: 4 }
            Row { spacing: 8
                Btn { text: "Keep drawing"; primary: true; implicitHeight: 32; onClicked: sure.close() }
                Btn { text: "Leave"; implicitHeight: 32; danger: true; onClicked: { sure.close(); page.leave() } } }
        }
    }
}
