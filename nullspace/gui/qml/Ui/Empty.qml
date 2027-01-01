import QtQuick

// What a page says when it has nothing to show.
Column {
    id: root
    property string icon: "car-front"
    property string title
    property string text
    property alias action: action.data
    spacing: 6
    width: Math.min(340, parent ? parent.width - 40 : 340)
    Rectangle {
        anchors.horizontalCenter: parent.horizontalCenter
        width: 44; height: 44; radius: 12
        color: Theme.hover
        Icon { anchors.centerIn: parent; icon: root.icon; size: 20; color: Theme.text3 }
    }
    Item { width: 1; height: 4 }
    Txt { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: root.title; font.pixelSize: 14; font.weight: Font.DemiBold }
    Txt { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: root.text; visible: text; color: Theme.text2; wrapMode: Text.WordWrap; lineHeight: 1.25 }
    Item { id: action; anchors.horizontalCenter: parent.horizontalCenter; width: childrenRect.width; height: childrenRect.height ? childrenRect.height + 10 : 0 }
}
