import QtQuick
import QtQuick.Shapes

// A car from above.
Item {
    id: root
    property color paint: Theme.car
    property bool amber: false
    property bool flip: false
    readonly property color glass: amber ? "#a8690f" : Qt.darker(paint, Theme.dark ? 1.5 : 1.35)
    transform: Scale { origin.y: root.height / 2; yScale: root.flip ? -1 : 1 }
    Rectangle { anchors.fill: parent; radius: width * 0.3; color: root.paint }
    Shape {
        anchors.fill: parent
        preferredRendererType: Shape.CurveRenderer
        ShapePath {
            strokeColor: "transparent"; fillColor: root.glass
            PathSvg { path: { const w = root.width, h = root.height; return `M${w * .14} ${h * .3}Q${w / 2} ${h * .2} ${w * .86} ${h * .3}L${w * .79} ${h * .42}H${w * .21}Z M${w * .21} ${h * .77}H${w * .79}L${w * .83} ${h * .86}Q${w / 2} ${h * .91} ${w * .17} ${h * .86}Z` } }
        }
    }
    Rectangle { x: parent.width * 0.21; y: parent.height * 0.44; width: parent.width * 0.58; height: parent.height * 0.3; radius: 3; color: Qt.darker(root.paint, Theme.dark ? 0.8 : 1.12) }
}
