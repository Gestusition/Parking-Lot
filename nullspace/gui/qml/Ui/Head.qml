import QtQuick
import QtQuick.Layouts

// The line on top of every page and side panel.
Item {
    id: root
    property string title
    property string note
    default property alias actions: right.data
    property alias before: left.data
    property alias after: middle.data
    implicitHeight: 50
    Layout.fillWidth: true
    Row {
        anchors { left: parent.left; leftMargin: 16; verticalCenter: parent.verticalCenter }
        spacing: 10
        Row { id: left; spacing: 8; anchors.verticalCenter: parent.verticalCenter }
        Txt { text: root.title; visible: text; font.pixelSize: 14; font.weight: Font.DemiBold; anchors.verticalCenter: parent.verticalCenter }
        Txt { text: root.note; visible: text; color: Theme.text3; anchors.verticalCenter: parent.verticalCenter }
        Row { id: middle; spacing: 6; anchors.verticalCenter: parent.verticalCenter }
    }
    Row {
        id: right
        anchors { right: parent.right; rightMargin: 16; verticalCenter: parent.verticalCenter }
        spacing: 8
    }
    Rectangle { width: parent.width; height: 1; anchors.bottom: parent.bottom; color: Theme.faint }
}
