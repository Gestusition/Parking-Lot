import QtQuick
import Ui

// Problems of the cameras and the models, and what went wrong when the program started.
Item {
    id: root
    readonly property bool loading: app.status === "Loading the models..."
    readonly property string text: [app.notices, app.status].filter(t => t).join("\n")
    implicitHeight: text ? label.implicitHeight + 20 : 0
    visible: text
    Rectangle { anchors.fill: parent; topLeftRadius: 11; topRightRadius: 11; color: root.loading && !app.notices ? Theme.side : Theme.amberSoft }
    Icon { id: sign; x: 16; y: 11; icon: root.loading && !app.notices ? "clock" : "triangle-alert"; size: 15; color: root.loading && !app.notices ? Theme.text3 : Theme.amber }
    Txt {
        id: label
        anchors { left: sign.right; leftMargin: 9; right: close.left; rightMargin: 10; verticalCenter: parent.verticalCenter }
        text: root.text; wrapMode: Text.WordWrap; lineHeight: 1.2; maximumLineCount: 6
    }
    Btn { id: close; anchors { right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter } icon: "x"; flat: true; visible: app.notices; hint: "Hide"; onClicked: app.hideNotices() }
}
