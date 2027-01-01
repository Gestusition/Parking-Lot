import QtQuick
import QtQuick.Controls

TextField {
    id: root
    property bool wrong: false
    implicitHeight: 32
    leftPadding: 10; rightPadding: 10
    color: Theme.text
    placeholderTextColor: Theme.text3
    selectionColor: Theme.button
    selectedTextColor: Theme.buttonInk
    selectByMouse: true
    font.pixelSize: 13
    background: Rectangle {
        radius: 7
        color: Theme.panel
        border.color: root.wrong ? Theme.red : root.activeFocus ? Theme.text3 : Theme.edge
    }
}
