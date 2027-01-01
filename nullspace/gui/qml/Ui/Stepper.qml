import QtQuick

// A number with a minus and a plus. It can also be typed.
Rectangle {
    id: root
    property real value: 0
    property real from: 0
    property real to: 100
    property real step: 1
    property int digits: 0
    signal edited(real value)
    implicitWidth: 104
    implicitHeight: 32
    radius: 7
    color: Theme.panel
    border.color: input.activeFocus ? Theme.text3 : Theme.edge

    function set(v) {
        v = Math.min(to, Math.max(from, Number(v.toFixed(digits))))
        if (v !== value) edited(v)
        input.text = Qt.binding(() => root.value.toFixed(root.digits))
    }
    component Part: Item {
        property string icon
        signal clicked()
        width: 30; height: parent.height
        Icon { anchors.centerIn: parent; icon: parent.icon; size: 13 }
        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: parent.clicked() }
    }
    Part { icon: "minus"; onClicked: root.set(root.value - root.step) }
    TextInput {
        id: input
        anchors { fill: parent; leftMargin: 30; rightMargin: 30 }
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        text: root.value.toFixed(root.digits)
        color: Theme.text
        font.weight: Font.Medium
        selectByMouse: true
        selectionColor: Theme.button
        selectedTextColor: Theme.buttonInk
        activeFocusOnTab: true
        Accessible.role: Accessible.SpinBox
        onActiveFocusChanged: if (activeFocus) selectAll()
        onEditingFinished: { const v = parseFloat(text.replace(",", ".")); root.set(isNaN(v) ? root.value : v) }
        Keys.onUpPressed: root.set(root.value + root.step)
        Keys.onDownPressed: root.set(root.value - root.step)
    }
    Part { icon: "plus"; anchors.right: parent.right; onClicked: root.set(root.value + root.step) }
}
