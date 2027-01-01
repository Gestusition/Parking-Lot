import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import Ui

ColumnLayout {
    id: page
    property string kind: "week"
    property int steps: 0
    property string area: ""
    property var data_: app.report(kind, steps, area)
    spacing: 0
    function load() { data_ = app.report(kind, steps, area) }
    onKindChanged: { steps = 0; load() }
    onStepsChanged: load()
    onAreaChanged: load()
    property string minute: app.clock      // a month takes a moment, so not after every car
    onMinuteChanged: if (steps === 0) load()

    Head {
        title: "Reports"
        after: Pick { visible: win.areas.length > 1; options: win.areaOptions; value: page.area; onPicked: v => page.area = v }
        Segmented { options: [{ value: "day", text: "Day" }, { value: "week", text: "Week" }, { value: "month", text: "Month" }]; value: page.kind; onPicked: v => page.kind = v }
        Rectangle {
            width: 236; height: 28; radius: 7; color: Theme.panel; border.color: Theme.line
            Btn { x: 1; y: 1; implicitHeight: 26; flat: true; icon: "chevron-left"; hint: "Earlier"; onClicked: page.steps-- }
            Txt { anchors.centerIn: parent; text: page.data_.title; font.weight: Font.Medium }
            Btn { anchors.right: parent.right; anchors.rightMargin: 1; y: 1; implicitHeight: 26; flat: true; icon: "chevron-right"; hint: "Later"; enabled: !page.data_.future; onClicked: page.steps++ }
        }
        Btn { icon: "download"; text: "Export CSV"; enabled: !page.data_.empty; onClicked: file.open() }
    }

    Row {
        id: cards
        Layout.fillWidth: true
        Layout.preferredHeight: 116
        Repeater {
            model: page.data_.cards
            Item {
                id: card
                required property var modelData
                required property int index
                width: cards.width / 4; height: 116
                Rectangle { width: 1; height: parent.height; color: Theme.faint; visible: card.index }
                Column {
                    x: 24; width: parent.width - 36; anchors.verticalCenter: parent.verticalCenter
                    spacing: 3
                    Txt { width: parent.width; text: card.modelData.name; color: Theme.text2 }
                    Txt { width: parent.width; text: card.modelData.value; font.pixelSize: 25; font.weight: Font.Medium; font.letterSpacing: -0.6; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 17 }
                    Txt { width: parent.width; text: card.modelData.note; font.pixelSize: 12; color: Theme.text3 }
                }
            }
        }
    }
    Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.faint }

    Item {
        id: heat
        Layout.fillWidth: true
        readonly property var rows: page.data_.heat
        readonly property real line: Math.max(20, Math.min(38, (page.height - 166 - 250 - 100) / 7)) * (rows.length === 1 ? 1.4 : 1)
        // The hours with cars, and at least the day from 7 to 22.
        readonly property var hours: {
            let first = 7, last = 22
            const some = Math.max(...rows.map(r => Math.max(...r.values))) * 0.3
            for (const r of rows) r.values.forEach((v, h) => { if (v > 0 && v >= some) { first = Math.min(first, h); last = Math.max(last, h) } })
            const all = []
            for (let h = first; h <= last; h++) all.push(h)
            return all
        }
        readonly property real cell: (width - 48 - 48) / hours.length
        property var over: null      // the cell under the pointer
        readonly property var busy: page.data_.busyDay < 0 ? null : { row: rows.findIndex(r => r.name === ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"][page.data_.busyDay]), hour: page.data_.busyHour }
        readonly property var told: over || busy
        readonly property int toldColumn: told ? hours.indexOf(told.hour) : -1
        implicitHeight: 50 + rows.length * line + 38
        function shade(v) { return v < 0 ? "transparent" : Theme.mix(Theme.panel, Theme.text, 0.05 + 0.9 * Math.pow(v / 100, 1.25)) }

        Txt { x: 24; y: 18; text: "How full, hour by hour"; font.weight: Font.DemiBold }
        Row {
            anchors { right: parent.right; rightMargin: 24 }
            y: 19; spacing: 8
            Txt { text: "Empty"; font.pixelSize: 12; color: Theme.text3 }
            Rectangle { width: 120; height: 8; radius: 4; anchors.verticalCenter: parent.verticalCenter
                gradient: Gradient { orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: heat.shade(0) } GradientStop { position: 0.5; color: heat.shade(50) } GradientStop { position: 1; color: heat.shade(100) } } }
            Txt { text: "Full"; font.pixelSize: 12; color: Theme.text3 }
        }
        Repeater {
            model: heat.rows
            Item {
                id: day
                required property var modelData
                required property int index
                x: 24; y: 50 + index * heat.line; width: heat.width - 48; height: heat.line
                Txt { anchors.verticalCenter: parent.verticalCenter; text: day.modelData.name.slice(0, 3); color: Theme.text2 }
                Repeater {
                    model: heat.hours
                    Rectangle {
                        required property int modelData
                        required property int index
                        readonly property real value: day.modelData.values[modelData]
                        x: 48 + index * heat.cell; width: heat.cell - 3; height: heat.line - 3
                        radius: 5
                        color: heat.shade(value)
                        border.width: value < 0 ? 1 : 0
                        border.color: Theme.faint
                    }
                }
            }
        }
        Repeater {
            model: heat.hours
            Txt { required property int modelData; required property int index; x: 72 + index * heat.cell; y: 50 + heat.rows.length * heat.line + 2; text: String(modelData).padStart(2, "0"); font.pixelSize: 11; color: Theme.text3 }
        }
        MouseArea {
            x: 72; y: 50; width: heat.cell * heat.hours.length; height: heat.rows.length * heat.line
            hoverEnabled: true
            onPositionChanged: m => {
                const row = Math.min(heat.rows.length - 1, Math.floor(m.y / heat.line)), hour = heat.hours[Math.min(heat.hours.length - 1, Math.floor(m.x / heat.cell))]
                heat.over = heat.rows[row].values[hour] < 0 ? null : { row: row, hour: hour }
            }
            onExited: heat.over = null
        }
        Rectangle {
            visible: !!heat.told && heat.toldColumn >= 0
            x: visible ? 72 + heat.toldColumn * heat.cell - 3 : 0
            y: visible ? 50 + heat.told.row * heat.line - 3 : 0
            width: heat.cell + 3; height: heat.line + 3; radius: 7
            color: "transparent"; border.width: 2; border.color: Theme.text
        }
        Pop {
            id: tip
            visible: !!heat.told && heat.toldColumn >= 0
            readonly property bool flip: heat.toldColumn > heat.hours.length * 0.7
            width: what.implicitWidth + 24; height: 46; radius: 9
            x: visible ? 72 + (heat.toldColumn + (flip ? 0 : 1)) * heat.cell + (flip ? -width - 6 : 4) : 0
            y: visible ? 50 + heat.told.row * heat.line + heat.line / 2 - 23 : 0
            Column {
                id: what
                x: 12; anchors.verticalCenter: parent.verticalCenter
                Txt { text: heat.told && heat.rows[heat.told.row] ? Math.round(heat.rows[heat.told.row].values[heat.told.hour]) + "% full" : ""; font.weight: Font.DemiBold }
                Txt { text: heat.told && heat.rows[heat.told.row] ? `${heat.rows[heat.told.row].name}, ${String(heat.told.hour).padStart(2, "0")}:00 to ${String(heat.told.hour + 1).padStart(2, "0")}:00` : ""; font.pixelSize: 12; color: Theme.text3 }
            }
        }
    }
    Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.faint }

    RowLayout {
        Layout.fillWidth: true
        Layout.fillHeight: true
        spacing: 0
        Item {
            id: bars
            visible: page.kind !== "day"
            Layout.preferredWidth: 1
            Layout.fillWidth: true
            Layout.fillHeight: true
            readonly property var days: page.data_.days
            readonly property int most: Math.max(1, ...days.map(d => d.count))
            readonly property real each: (width - 48) / days.length
            Txt { x: 24; y: 18; text: "Vehicles per day"; font.weight: Font.DemiBold }
            Repeater {
                model: bars.days
                Item {
                    id: bar
                    required property var modelData
                    required property int index
                    readonly property bool best: modelData.count === bars.most
                    readonly property bool tight: bars.each < 34
                    x: 24 + index * bars.each; y: 46; width: bars.each; height: bars.height - 46 - 16
                    Rectangle {
                        width: Math.min(40, parent.width * 0.68); height: Math.max(bar.modelData.count ? 3 : 0, (parent.height - 42) * bar.modelData.count / bars.most)
                        y: parent.height - 20 - height
                        topLeftRadius: bar.tight ? 2 : 5; topRightRadius: bar.tight ? 2 : 5
                        color: bar.best ? Theme.text : Qt.alpha(Theme.text3, 0.42)
                        Txt { visible: (!bar.tight || bar.best) && bar.modelData.count; anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.top; bottomMargin: 4 } text: bar.modelData.count; font.pixelSize: 12; font.weight: bar.best ? Font.DemiBold : Font.Normal; color: bar.best ? Theme.text : Theme.text2 }
                        Txt { visible: !bar.tight || bar.index % 5 === 0; anchors { horizontalCenter: parent.horizontalCenter; top: parent.bottom; topMargin: 5 } text: bar.modelData.name; font.pixelSize: 12; color: Theme.text3 }
                    }
                }
            }
        }
        Rectangle { visible: bars.visible; Layout.fillHeight: true; implicitWidth: 1; color: Theme.faint }
        Item {
            id: stays
            Layout.preferredWidth: 1
            Layout.fillWidth: true
            Layout.fillHeight: true
            readonly property int most: Math.max(1, ...page.data_.stays.map(s => s.percent))
            readonly property real line: Math.min(38, (height - 60) / 6)
            Txt { x: 24; y: 18; text: "How long they stay"; font.weight: Font.DemiBold }
            Repeater {
                model: page.data_.stays
                Item {
                    id: stay
                    required property var modelData
                    required property int index
                    readonly property bool best: modelData.percent === stays.most
                    x: 24; y: 48 + index * stays.line; width: stays.width - 48; height: stays.line
                    Txt { anchors.verticalCenter: parent.verticalCenter; text: stay.modelData.name; color: Theme.text2 }
                    Rectangle { x: 112; anchors.verticalCenter: parent.verticalCenter; height: Math.min(16, stays.line * 0.5); width: Math.max(stay.modelData.percent ? 3 : 0, (parent.width - 112 - 52) * stay.modelData.percent / stays.most); topRightRadius: 4; bottomRightRadius: 4; color: stay.best ? Theme.text : Qt.alpha(Theme.text3, 0.42) }
                    Txt { anchors { right: parent.right; verticalCenter: parent.verticalCenter } text: stay.modelData.percent + "%"; font.weight: stay.best ? Font.DemiBold : Font.Normal }
                }
            }
        }
    }
    FileDialog {
        id: file
        fileMode: FileDialog.SaveFile
        defaultSuffix: "csv"
        nameFilters: ["CSV (*.csv)"]
        onAccepted: { const problem = app.exportReport(selectedFile, page.kind, page.steps, page.area); win.tell(problem || "Saved") }
    }
}
