import QtQuick

// A number plate as it looks on a car.
Rectangle {
    id: root
    property string text
    property real size: 15
    implicitHeight: size * 1.6
    implicitWidth: band.width + label.implicitWidth + size
    radius: size * 0.3
    color: "#ffffff"
    border.color: "#33000000"
    Rectangle {
        id: band
        x: 1; y: 1
        width: root.size * 0.8
        height: parent.height - 2
        topLeftRadius: root.radius - 1
        bottomLeftRadius: root.radius - 1
        color: "#1d4ed8"
        visible: /^\d\d [A-Z]{1,3} \d+$/.test(root.text)
        Text {
            anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: root.size * 0.12 }
            text: "TR"; color: "white"; font.pixelSize: Math.max(5, root.size * 0.42); font.weight: Font.DemiBold
        }
    }
    Text {
        id: label
        anchors { left: band.right; leftMargin: root.size * 0.5; verticalCenter: parent.verticalCenter }
        text: root.text || "?"; color: "#111111"
        font.pixelSize: root.size; font.weight: Font.DemiBold; font.letterSpacing: 0.3
    }
}
