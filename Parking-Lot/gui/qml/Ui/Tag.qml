import QtQuick

Rectangle {
    id: root
    property string text
    property bool amber: true
    implicitWidth: label.implicitWidth + 14
    implicitHeight: 21
    radius: 6
    color: amber ? Theme.amberSoft : Theme.greenSoft
    Txt { id: label; anchors.centerIn: parent; text: root.text; font.pixelSize: 12; font.weight: Font.Medium; color: root.amber ? Theme.amber : Theme.green }
}
