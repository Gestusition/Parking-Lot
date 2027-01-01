import QtQuick
import Ui

// A short message that goes away by itself.
Rectangle {
    id: root
    function show(text) { label.text = text; opacity = 1; timer.restart() }
    width: label.implicitWidth + 32
    height: 40
    radius: 10
    color: Theme.button
    opacity: 0
    visible: opacity > 0
    z: 10
    Behavior on opacity { NumberAnimation { duration: 140 } }
    Txt { id: label; anchors.centerIn: parent; color: Theme.buttonInk; font.weight: Font.Medium }
    Timer { id: timer; interval: 4000; onTriggered: root.opacity = 0 }
}
