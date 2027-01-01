import QtQuick

// A few choices side by side. options: [{value, text}]
Rectangle {
    id: root
    property var options: []
    property var value
    signal picked(var value)

    implicitWidth: row.implicitWidth + 4
    implicitHeight: 28
    radius: 8
    color: Theme.side
    border.color: Theme.faint
    Row {
        id: row
        x: 2; y: 2
        Repeater {
            model: root.options
            Rectangle {
                id: part
                required property var modelData
                readonly property bool on: modelData.value === root.value
                width: label.implicitWidth + 20
                height: 24
                radius: 6
                color: on ? (Theme.dark ? "#2a2a2f" : Theme.panel) : "transparent"
                border.width: on || activeFocus ? 1 : 0
                border.color: activeFocus ? Theme.text3 : Theme.edge
                activeFocusOnTab: true
                Accessible.role: Accessible.RadioButton
                Accessible.name: modelData.text
                Accessible.checked: on
                Accessible.onPressAction: root.picked(modelData.value)
                Keys.onReturnPressed: root.picked(modelData.value)
                Keys.onSpacePressed: root.picked(modelData.value)
                Txt {
                    id: label
                    anchors.centerIn: parent
                    text: part.modelData.text
                    font.pixelSize: 12
                    font.weight: Font.Medium
                    color: part.on ? Theme.text : Theme.text3
                }
                MouseArea {
                    anchors.fill: parent
                    cursorShape: Qt.PointingHandCursor
                    onClicked: root.picked(part.modelData.value)
                }
            }
        }
    }
}
