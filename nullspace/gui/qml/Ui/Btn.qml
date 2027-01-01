import QtQuick

// A button with an icon, a text or both.
Rectangle {
    id: root
    property string text
    property string icon
    property bool primary: false
    property bool flat: false
    property bool danger: false
    property string hint
    signal clicked()

    readonly property color ink: !enabled ? Theme.text3 : primary ? Theme.buttonInk : danger ? Theme.red : Theme.text2
    implicitHeight: 28
    implicitWidth: text ? row.implicitWidth + 20 : 28
    radius: 7
    opacity: enabled || primary ? 1 : 0.55
    color: primary ? (enabled ? Theme.button : Theme.hover) : mouse.containsMouse || activeFocus ? Theme.hover : flat ? "transparent" : Theme.panel
    border.width: primary || flat ? 0 : 1
    border.color: activeFocus ? Theme.text3 : Theme.line
    activeFocusOnTab: enabled
    Accessible.role: Accessible.Button
    Accessible.name: text || hint
    Accessible.onPressAction: clicked()
    Keys.onReturnPressed: clicked()
    Keys.onSpacePressed: clicked()

    Row {
        id: row
        anchors.centerIn: parent
        spacing: 6
        Icon { icon: root.icon; size: 14; color: root.ink; visible: root.icon; anchors.verticalCenter: parent.verticalCenter }
        Txt { text: root.text; color: root.ink; font.weight: Font.Medium; visible: text; anchors.verticalCenter: parent.verticalCenter }
    }
    MouseArea {
        id: mouse
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: root.clicked()
    }
    Hint { text: root.hint; show: mouse.containsMouse && !!root.hint }
}
