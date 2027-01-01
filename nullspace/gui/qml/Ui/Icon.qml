import QtQuick
import QtQuick.Controls.impl

IconImage {
    property int size: 15
    property string icon
    source: icon ? iconFolder + icon + ".svg" : ""
    sourceSize: Qt.size(size, size)
    width: size
    height: size
    color: Theme.text2
}
