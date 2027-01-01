import QtQuick

// One line of a side panel: what it is, and its value.
Item {
    id: root
    property string name
    property string value
    property int wide: 108
    implicitHeight: 30
    width: parent ? parent.width : 200
    visible: value
    Txt { text: root.name; color: Theme.text3; anchors.verticalCenter: parent.verticalCenter; width: root.wide }
    Txt { x: root.wide + 10; width: parent.width - x; text: root.value; font.weight: Font.Medium; anchors.verticalCenter: parent.verticalCenter }
}
