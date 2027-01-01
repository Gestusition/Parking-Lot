import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Ui

ColumnLayout {
    id: page
    property var draft: app.settings()
    property string before: JSON.stringify(app.settings())
    readonly property bool dirty: JSON.stringify(draft) !== before
    property string problem
    spacing: 0
    function set(name, value) { const d = Object.assign({}, draft); d[name] = value; draft = d; problem = "" }
    function setCamera(i, name, value) { const c = draft.cameras.map(c => Object.assign({}, c)); c[i][name] = value; set("cameras", c) }
    function addCamera() {
        let n = draft.cameras.length + 1
        while (draft.cameras.some(c => c.name === "Camera " + n)) n++
        set("cameras", draft.cameras.concat([{ name: "Camera " + n, source: "" }]))
    }
    function save() {
        const first = app.firstStart
        problem = app.saveSettings(draft)
        if (problem) return
        before = JSON.stringify(draft)
        win.tell("Settings saved")
        if (first) win.showCamera(draft.cameras.length === 1 ? draft.cameras[0].name : "")
    }
    Shortcut { sequences: [StandardKey.Save]; onActivated: page.save() }

    Head {
        title: app.firstStart ? "Welcome" : "Settings"
        after: Txt { visible: page.dirty && !app.firstStart; text: "Not saved yet"; color: Theme.text3 }
        Btn { text: "Discard"; visible: page.dirty && !app.firstStart; onClicked: { page.draft = app.settings(); page.problem = "" } }
        Btn { text: app.firstStart ? "Save and start" : "Save"; primary: true; enabled: page.dirty || app.firstStart; onClicked: page.save() }
    }

    component Group: Column {
        property string title
        property string text
        default property alias content: inner.data
        width: parent.width
        spacing: 4
        topPadding: 26
        Txt { text: parent.title; font.pixelSize: 14; font.weight: Font.DemiBold }
        Txt { width: parent.width; visible: text; text: parent.text; color: Theme.text3; wrapMode: Text.WordWrap; lineHeight: 1.25 }
        Item { width: 1; height: 6 }
        Rectangle { width: parent.width; height: inner.height; radius: 10; color: Theme.panel; border.color: Theme.line
            Column { id: inner; width: parent.width } }
    }
    component Line: Item {
        id: line
        property string name
        property string note
        property bool first: false
        default property alias control: slot.data
        width: parent.width
        height: Math.max(56, words.implicitHeight + 22)
        Rectangle { visible: !line.first; x: 16; width: parent.width - 32; height: 1; color: Theme.faint }
        Column { id: words; x: 16; width: parent.width - slot.width - 56; anchors.verticalCenter: parent.verticalCenter; spacing: 2
            Txt { width: parent.width; text: line.name; font.weight: Font.Medium }
            Txt { width: parent.width; visible: text; text: line.note; color: Theme.text3; wrapMode: Text.WordWrap; font.pixelSize: 12; lineHeight: 1.2 } }
        Item { id: slot; anchors { right: parent.right; rightMargin: 16; verticalCenter: parent.verticalCenter } width: childrenRect.width; height: childrenRect.height }
    }

    Flickable {
        Layout.fillWidth: true
        Layout.fillHeight: true
        contentHeight: body.height + 60
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: Scroll {}
        Column {
            id: body
            width: Math.min(680, parent.width - 64)
            anchors.horizontalCenter: parent.horizontalCenter

            Rectangle { visible: page.problem; width: parent.width; height: visible ? 62 : 0; color: "transparent"
                Rectangle { anchors { fill: parent; topMargin: 20 } radius: 8; color: Theme.amberSoft
                    Txt { anchors { fill: parent; leftMargin: 14; rightMargin: 14 } verticalAlignment: Text.AlignVCenter; text: page.problem; wrapMode: Text.WordWrap } } }

            Group {
                title: "Cameras"
                text: "A camera number such as 0, a video file, or the RTSP address of the camera."
                Repeater {
                    model: page.draft.cameras.length
                    Item {
                        id: cam
                        required property int index
                        readonly property var value: page.draft.cameras[index] || { name: "", source: "" }
                        width: parent.width; height: 52
                        Rectangle { visible: cam.index; x: 16; width: parent.width - 32; height: 1; color: Theme.faint }
                        Field { id: name; x: 16; width: 160; anchors.verticalCenter: parent.verticalCenter; text: cam.value.name; placeholderText: "Name"; onTextEdited: page.setCamera(cam.index, "name", text); Accessible.name: "Name of camera " + (cam.index + 1) }
                        Field { anchors { left: name.right; leftMargin: 8; right: trash.left; rightMargin: 6; verticalCenter: parent.verticalCenter } text: cam.value.source; placeholderText: "0 or rtsp://user:password@192.168.1.20/stream"; onTextEdited: page.setCamera(cam.index, "source", text); Accessible.name: "Source of camera " + (cam.index + 1) }
                        Btn { id: trash; anchors { right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter } icon: "trash-2"; flat: true; hint: "Remove"; enabled: page.draft.cameras.length > 1; onClicked: page.set("cameras", page.draft.cameras.filter((_, i) => i !== cam.index)) }
                    }
                }
                Item { width: parent.width; height: 48
                    Rectangle { x: 16; width: parent.width - 32; height: 1; color: Theme.faint }
                    Btn { x: 12; anchors.verticalCenter: parent.verticalCenter; flat: true; icon: "plus"; text: "Add camera"; onClicked: page.addCamera() } }
                Line { name: "Plate camera at the entrance"; note: "Optional. It reads plates far better than a camera that looks at the whole car park."
                    Field { width: 270; text: page.draft.gate_source; placeholderText: "Off"; onTextEdited: page.set("gate_source", text) } }
            }
            Group {
                visible: !app.firstStart
                title: "Plates and pictures"
                text: "Plates and pictures of cars are personal data. They are deleted together."
                Line { first: true; name: "Read number plates"; Toggle { checked: page.draft.plates_enabled; onToggled: v => page.set("plates_enabled", v) } }
                Line { name: "Keep a picture of every parked car"; Toggle { checked: page.draft.photos_enabled; onToggled: v => page.set("photos_enabled", v) } }
                Line { name: "Delete them after"; note: "Days after the car has left"; Stepper { from: 1; to: 365; value: page.draft.plate_retention_days; onEdited: v => page.set("plate_retention_days", v) } }
            }
            Group {
                visible: !app.firstStart
                title: "Alerts"
                Line { first: true; name: "Long stay"; note: "Hours until you are told. 0 turns it off."; Stepper { from: 0; to: 240; value: page.draft.alert_stay_hours; onEdited: v => page.set("alert_stay_hours", v) } }
                Line { name: "Nearly full"; note: "Percent of the spaces of a camera. 0 turns it off."; Stepper { from: 0; to: 100; step: 5; value: page.draft.alert_full_percent; onEdited: v => page.set("alert_full_percent", v) } }
            }
            Group {
                visible: !app.firstStart
                title: "Detection"
                text: "These fit most car parks. Measure your own with measure.py before you change them."
                Line { first: true; name: "Runs on"; note: app.device ? "Now: " + app.device : "The graphics card is much faster"
                    Segmented { options: [{ value: "auto", text: "Auto" }, { value: "cpu", text: "CPU" }, { value: "gpu", text: "GPU" }]; value: page.draft.device; onPicked: v => page.set("device", v) } }
                Line { name: "Look closer"; note: "Also looks at enlarged parts of the picture. 1 is off and about 5 times as fast."; Stepper { from: 1; to: 4; value: page.draft.tiles; onEdited: v => page.set("tiles", v) } }
                Line { name: "Detection confidence"; Stepper { from: 0.05; to: 0.95; step: 0.05; digits: 2; value: page.draft.confidence; onEdited: v => page.set("confidence", v) } }
                Line { name: "Minimum overlap with a space"; Stepper { from: 0.05; to: 0.95; step: 0.05; digits: 2; value: page.draft.min_overlap; onEdited: v => page.set("min_overlap", v) } }
                Line { name: "Seconds until taken"; Stepper { from: 0.5; to: 60; step: 0.5; digits: 1; value: page.draft.enter_seconds; onEdited: v => page.set("enter_seconds", v) } }
                Line { name: "Seconds until free"; Stepper { from: 0.5; to: 60; step: 0.5; digits: 1; value: page.draft.leave_seconds; onEdited: v => page.set("leave_seconds", v) } }
                Line { name: "Pictures per second"; Stepper { from: 1; to: 30; value: page.draft.process_fps; onEdited: v => page.set("process_fps", v) } }
            }
            Group {
                visible: !app.firstStart
                title: "Toy cars on a table"
                text: "Compares every space with a picture of the empty table. It reacts to any object, so leave it off in a real car park."
                Line { first: true; name: "Compare with the empty picture"; Toggle { checked: page.draft.reference_fallback; onToggled: v => page.set("reference_fallback", v) } }
                Line { visible: app.canCompare; height: visible ? 56 : 0; name: "Empty picture"; note: "Empty the table first"; Btn { text: "Save empty picture"; enabled: app.running; onClicked: { app.calibrate(); win.tell("The empty picture is saved") } } }
            }
            Group {
                visible: !app.firstStart
                title: "Window"
                Line { first: true; name: "Theme"; Segmented { options: [{ value: "light", text: "Light" }, { value: "dark", text: "Dark" }, { value: "system", text: "Like the computer" }]; value: page.draft.theme; onPicked: v => { page.set("theme", v) } } }
                Line { visible: app.signUrl; height: visible ? 60 : 0; name: "Guidance sign"; note: "Open this address on the screen at the entrance. It shows the number of free spaces, and no plates."; Btn { text: app.signUrl.replace("http://", "").replace("/", ""); onClicked: app.openSign() } }
            }
        }
    }
}
