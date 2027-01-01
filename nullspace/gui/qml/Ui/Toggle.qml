import QtQuick

Rectangle {
    id: root
    property bool checked: false
    signal toggled(bool checked)
    implicitWidth: 34
    implicitHeight: 20
    radius: 10
    color: checked ? Theme.button : Theme.car
    border.width: activeFocus ? 2 : 0
    border.color: Theme.text3
    activeFocusOnTab: true
    Accessible.role: Accessible.CheckBox
    Accessible.checked: checked
    Accessible.onPressAction: toggled(!checked)
    Keys.onSpacePressed: toggled(!checked)
    Behavior on color { ColorAnimation { duration: 120 } }
    Rectangle {
        width: 14; height: 14; radius: 7; y: 3
        x: root.checked ? 17 : 3
        color: root.checked ? Theme.buttonInk : "#ffffff"
        Behavior on x { NumberAnimation { duration: 120; easing.type: Easing.OutCubic } }
    }
    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.toggled(!root.checked) }
}
