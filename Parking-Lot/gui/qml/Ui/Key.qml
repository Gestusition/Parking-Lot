import QtQuick

// A key of the keyboard.
Rectangle {
    property alias text: label.text
    implicitWidth: Math.max(18, label.implicitWidth + 10)
    implicitHeight: 18
    radius: 4
    color: Theme.hover
    Txt { id: label; anchors.centerIn: parent; font.pixelSize: 11; font.weight: Font.Medium; color: Theme.text3 }
}
