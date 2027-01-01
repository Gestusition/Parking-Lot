import QtQuick
import QtQuick.Controls

ToolTip {
    id: root
    property bool show: false
    visible: show
    delay: 500
    padding: 7
    contentItem: Txt { text: root.text; font.pixelSize: 12; color: Theme.buttonInk }
    background: Rectangle { color: Theme.button; radius: 6 }
}
