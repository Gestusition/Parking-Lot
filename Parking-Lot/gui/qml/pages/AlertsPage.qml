import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Ui

RowLayout {
    id: page
    property var chosen: null          // { kind, item }
    property var info: ({})
    property int guess: 0              // a guess of the camera; guesses.length: typed
    readonly property var entry: chosen ? app.openAlerts.concat(app.doneAlerts).find(a => a.kind === chosen.kind && a.item === chosen.item) || null : null
    readonly property var guesses: info.guesses || []
    readonly property bool plate: !!entry && (entry.kind === "gate" || entry.kind === "plate")
    readonly property bool typing: guess >= guesses.length
    readonly property string answer: typing ? typed.text : guesses[guess].plate
    spacing: 0

    function choose(a) {
        chosen = a ? { kind: a.kind, item: a.item } : null
        info = a ? app.alert(a.kind, a.item) : {}
        guess = 0; typed.text = ""; problem.text = ""
    }
    function step(by) {
        const all = app.openAlerts.concat(app.doneAlerts), i = all.findIndex(a => chosen && a.kind === chosen.kind && a.item === chosen.item) + by
        if (i >= 0 && i < all.length) choose(all[i])
    }
    function following() { choose(app.openAlerts[0] || null) }
    function confirm() {
        if (!entry || !entry.open || !plate) return
        problem.text = app.confirmPlate(entry.kind, entry.item, answer)
        if (!problem.text) following()
    }
    function dismiss() { app.dismiss(entry.kind, entry.item); following() }
    Component.onCompleted: choose(app.openAlerts[0] || app.doneAlerts[0])
    Connections { target: app; function onHistoryChanged() { if (page.chosen && !page.entry) page.following(); else if (!page.chosen) page.following() } }
    Shortcut { sequence: "1"; enabled: page.plate && !typed.activeFocus; onActivated: page.guess = 0 }
    Shortcut { sequence: "2"; enabled: page.plate && !typed.activeFocus; onActivated: page.guess = Math.min(1, page.guesses.length) ; }
    Shortcut { sequence: "3"; enabled: page.plate && !typed.activeFocus; onActivated: page.guess = Math.min(2, page.guesses.length) }
    Shortcut { sequences: ["Return", "Enter"]; enabled: page.plate; onActivated: page.confirm() }
    Shortcut { sequence: "Down"; onActivated: page.step(1) }
    Shortcut { sequence: "Up"; onActivated: page.step(-1) }
    onTypingChanged: Qt.callLater(() => { if (typing && plate) typed.forceActiveFocus() })

    component Line: Item {
        id: line
        property var alert
        readonly property bool on: page.chosen && page.chosen.kind === alert.kind && page.chosen.item === alert.item
        width: parent ? parent.width : 0
        height: 62
        Rectangle { anchors { fill: parent; leftMargin: 8; rightMargin: 8 } radius: 9; color: line.on ? Theme.hover : mouse.containsMouse ? Theme.soft : "transparent" }
        Rectangle {
            id: sign
            x: 22; anchors.verticalCenter: parent.verticalCenter
            width: 32; height: 32; radius: 9
            color: line.alert.open ? Theme.amberSoft : Theme.side
            border.width: line.alert.open ? 0 : 1; border.color: Theme.faint
            Icon { anchors.centerIn: parent; icon: ({ gate: "scan-search", plate: "scan-search", stay: "clock", camera: "video-off", full: "circle-parking" })[line.alert.kind]; color: line.alert.open ? Theme.amber : Theme.text3 }
        }
        Txt { id: time; anchors { right: parent.right; rightMargin: 22 } y: 13; text: line.alert.time; font.pixelSize: 12; color: Theme.text3 }
        Column {
            anchors { left: sign.right; leftMargin: 13; right: time.left; rightMargin: 10; verticalCenter: parent.verticalCenter }
            spacing: 2
            Txt { width: parent.width; text: line.alert.title; font.weight: line.alert.open ? Font.DemiBold : Font.Medium; color: line.alert.open ? Theme.text : Theme.text2 }
            Txt { width: parent.width; text: line.alert.text; font.pixelSize: 12; color: Theme.text3 }
        }
        MouseArea { id: mouse; anchors.fill: parent; hoverEnabled: true; onClicked: page.choose(line.alert) }
    }

    ColumnLayout {
        Layout.fillWidth: false
        Layout.preferredWidth: Math.min(430, page.width * 0.38)
        Layout.fillHeight: true
        spacing: 0
        Head { title: "Alerts"; Btn { icon: "sliders-horizontal"; text: "Rules"; onClicked: win.go("settings") } }
        Flickable {
            Layout.fillWidth: true
            Layout.fillHeight: true
            contentHeight: all.height + 20
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: Scroll {}
            Column {
                id: all
                width: parent.width
                Txt { text: "Open"; visible: app.openAlerts.length; font.pixelSize: 12; font.weight: Font.Medium; color: Theme.text3; leftPadding: 22; topPadding: 14; bottomPadding: 8 }
                Repeater { model: app.openAlerts; Line { required property var modelData; alert: modelData } }
                Txt { text: "Resolved today"; visible: app.doneAlerts.length; font.pixelSize: 12; font.weight: Font.Medium; color: Theme.text3; leftPadding: 22; topPadding: 20; bottomPadding: 8 }
                Repeater { model: app.doneAlerts; Line { required property var modelData; alert: modelData } }
            }
        }
    }
    Rectangle { Layout.fillHeight: true; implicitWidth: 1; color: Theme.faint }
    Item {
        Layout.fillWidth: true
        Layout.fillHeight: true
        Empty { anchors.centerIn: parent; visible: !page.entry; icon: "check"; title: "Nothing to look at"; text: "Plates that are hard to read, long stays, full areas and cameras that fail show up here." }
        ColumnLayout {
            anchors.fill: parent
            spacing: 0
            visible: !!page.entry
            Head {
                note: page.entry ? (page.info.where ? page.info.where + ", " : "") + (page.info.time || page.entry.time) : ""
                Btn { text: page.plate ? "Leave as it is" : "Dismiss"; visible: !!page.entry && page.entry.open; onClicked: page.dismiss() }
                Btn { icon: "chevron-up"; hint: "Previous"; onClicked: page.step(-1) }
                Btn { icon: "chevron-down"; hint: "Next"; onClicked: page.step(1) }
            }
            Flickable {
                Layout.fillWidth: true
                Layout.fillHeight: true
                contentHeight: body.height + 40
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: Scroll {}
                Column {
                    id: body
                    width: Math.min(690, parent.width - 64)
                    anchors.horizontalCenter: parent.horizontalCenter
                    topPadding: 26
                    spacing: 0
                    Txt { width: parent.width; text: page.entry ? page.entry.title : ""; font.pixelSize: 20; font.weight: Font.DemiBold; font.letterSpacing: -0.4 }
                    Txt {
                        width: parent.width; topPadding: 5; bottomPadding: 20; color: Theme.text2; wrapMode: Text.WordWrap; lineHeight: 1.25
                        text: !page.entry ? "" : !page.entry.open || !page.plate ? page.entry.text
                            : page.guesses.length > 1 ? "The camera read more than one plate. Pick the right one or type it." : "This does not look like a normal plate. Confirm it or type the right one."
                    }
                    Row {
                        id: pictures
                        width: parent.width
                        spacing: 12
                        visible: page.plate || (!!page.entry && page.entry.kind === "stay")
                        readonly property bool close: !!page.info.close && page.info.close.toString() !== ""
                        Thumb { width: pictures.close ? parent.width - 224 : parent.width; height: Math.min(330, body.width * 0.46); radius: 10; source: page.info.photo || "" }
                        Column {
                            visible: pictures.close
                            spacing: 12
                            Thumb { width: 212; height: 84; radius: 10; source: page.info.close || "" }
                            Rectangle {
                                width: 212; height: facts.height + 16; radius: 10; color: Theme.side; border.color: Theme.faint
                                Column { id: facts; x: 14; y: 8; width: parent.width - 28
                                    Fact { wide: 60; name: "Camera"; value: page.info.where || "" }
                                    Fact { wide: 60; name: "Time"; value: page.info.time || "" } }
                            }
                        }
                    }
                    Item { width: 1; height: 20; visible: pictures.visible }

                    Column {        // which plate is it?
                        width: parent.width
                        spacing: 8
                        visible: page.plate && !!page.entry && page.entry.open
                        Repeater {
                            model: page.guesses.length + 1
                            Rectangle {
                                id: option
                                required property int index
                                readonly property bool typed_: index === page.guesses.length
                                readonly property bool on: page.guess === index
                                width: parent.width; height: 54; radius: 10
                                color: pointer.containsMouse && !on ? Theme.soft : "transparent"
                                border.width: on ? 2 : 1
                                border.color: on ? Theme.text : Theme.edge
                                Rectangle { x: 16; anchors.verticalCenter: parent.verticalCenter; width: 16; height: 16; radius: 8; color: "transparent"; border.width: option.on ? 5 : 1.5; border.color: option.on ? Theme.text : Theme.text3 }
                                Plate { visible: !option.typed_; x: 48; anchors.verticalCenter: parent.verticalCenter; size: 18; text: option.typed_ ? "" : page.guesses[option.index].plate }
                                Txt { visible: !option.typed_; x: 210; anchors.verticalCenter: parent.verticalCenter; color: Theme.text2; text: option.typed_ ? "" : page.guesses[option.index].sure }
                                Txt { visible: option.typed_ && !option.on; x: 48; anchors.verticalCenter: parent.verticalCenter; text: "Another plate"; color: Theme.text2 }
                                Key { anchors { right: parent.right; rightMargin: 16; verticalCenter: parent.verticalCenter } text: option.index + 1 }
                                MouseArea { id: pointer; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: page.guess = option.index }
                            }
                        }
                    }
                    Item {          // the field sits inside the last option and takes no room
                        width: 1; height: 0
                        visible: page.plate && page.typing && !!page.entry && page.entry.open
                        Field {
                            id: typed
                            x: 48; y: -43
                            width: 220; placeholderText: "Plate number"; font.capitalization: Font.AllUppercase; maximumLength: 14
                            wrong: !!problem.text
                            onAccepted: page.confirm()
                            Accessible.name: "Plate"
                        }
                    }
                    Txt { id: problem; visible: text; color: Theme.red; topPadding: 8; width: parent.width }
                    Item { width: 1; height: 18; visible: confirmRow.visible }
                    Row {
                        id: confirmRow
                        spacing: 10
                        visible: page.plate && !!page.entry && page.entry.open
                        Btn { primary: true; implicitHeight: 34; text: page.answer ? "Confirm " + page.answer.toUpperCase() : "Confirm"; enabled: page.answer; onClicked: page.confirm() }
                        Txt { text: "or press Enter"; color: Theme.text3; anchors.verticalCenter: parent.verticalCenter }
                    }

                    Column {        // a car that stays too long
                        width: parent.width
                        visible: !!page.entry && page.entry.kind === "stay"
                        Fact { name: "Plate"; value: page.info.plate || "" }
                        Fact { name: "Entered"; value: page.info.entered || "" }
                        Fact { name: "Left"; value: page.info.left || "" }
                        Fact { name: "Stay"; value: page.info.stay || "" }
                        Item { width: 1; height: 14 }
                        Btn { text: "Open this visit"; icon: "car-front"; implicitHeight: 32; onClicked: win.showVehicle(page.entry.item) }
                    }
                    Row {
                        spacing: 8
                        visible: !!page.entry && (page.entry.kind === "camera" || page.entry.kind === "full")
                        Btn { text: "Show this camera"; icon: "scan-eye"; implicitHeight: 32; visible: !!page.entry && win.areas.some(c => c.name === page.entry.subject); onClicked: win.showCamera(page.entry.subject) }
                        Btn { text: "Camera settings"; icon: "settings"; implicitHeight: 32; visible: !!page.entry && page.entry.kind === "camera"; onClicked: win.go("settings") }
                    }
                }
            }
        }
    }
}
