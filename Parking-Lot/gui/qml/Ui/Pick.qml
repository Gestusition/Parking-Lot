import QtQuick
import QtQuick.Controls

// A button that opens a list of choices. options: [{value, text}]
Btn {
    id: root
    property var options: []
    property var value
    property bool wide: false
    signal picked(var value)
    readonly property var current: options.find(o => o.value === value)

    implicitWidth: inner.implicitWidth + 22
    implicitHeight: wide ? 32 : 28
    Accessible.name: current ? current.text : ""
    onClicked: menu.opened ? menu.close() : menu.open()
    Row {
        id: inner
        anchors { left: parent.left; leftMargin: 11; verticalCenter: parent.verticalCenter }
        spacing: 6
        Txt {
            text: root.current ? root.current.text : ""
            font.weight: Font.Medium
            color: root.wide ? Theme.text : Theme.text2
            width: root.wide ? root.width - 44 : implicitWidth
        }
        Icon { icon: "chevron-down"; size: 13; color: Theme.text3; anchors.verticalCenter: parent.verticalCenter }
    }
    Popup {
        id: menu
        y: root.height + 4
        width: Math.max(root.width, 180)
        padding: 5
        height: Math.min(list.contentHeight + 10, 320)
        background: Pop {}
        contentItem: ListView {
            id: list
            model: root.options
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            currentIndex: root.options.findIndex(o => o.value === root.value)
            focus: true
            Keys.onReturnPressed: { root.picked(root.options[currentIndex].value); menu.close() }
            delegate: Rectangle {
                required property var modelData
                required property int index
                width: ListView.view.width
                height: 30
                radius: 6
                color: index === list.currentIndex ? Theme.hover : "transparent"
                Txt { x: 9; width: parent.width - 18; anchors.verticalCenter: parent.verticalCenter; text: modelData.text }
                MouseArea {
                    anchors.fill: parent
                    hoverEnabled: true
                    onEntered: list.currentIndex = index
                    onClicked: { root.picked(modelData.value); menu.close() }
                }
            }
        }
    }
}
