import QtQuick
import QtQuick.Shapes

// How many cars were inside today, and yesterday as a dotted line.
Item {
    id: root
    property var series: ({ today: [], yesterday: [], now: 0, first: 7 })
    readonly property int first: series.first !== undefined ? series.first : 7
    readonly property real most: Math.max(4, ...series.today.map(p => p.n), ...series.yesterday.map(p => p.n)) * 1.2
    readonly property real floor: height - 20
    readonly property var here: series.today.length ? series.today[series.today.length - 1] : { h: first, n: 0 }

    function px(h) { return (h - first) / (24 - first) * width }
    function py(n) { return 4 + (1 - n / most) * (floor - 4) }
    // A smooth line that never goes above or below its points.
    function curve(points) {
        const q = points.filter(p => p.h >= first).map(p => [px(p.h), py(p.n)])
        if (q.length < 2) return ""
        const k = q.slice(1).map((p, i) => (p[1] - q[i][1]) / Math.max(0.001, p[0] - q[i][0]))
        const t = q.map((_, i) => i === 0 ? k[0] : i === q.length - 1 ? k[i - 1]
                        : k[i - 1] * k[i] <= 0 ? 0 : 2 * k[i - 1] * k[i] / (k[i - 1] + k[i]))
        let d = "M" + q[0]
        for (let i = 1; i < q.length; i++) {
            const h = (q[i][0] - q[i - 1][0]) / 3
            d += `C${q[i - 1][0] + h} ${q[i - 1][1] + h * t[i - 1]} ${q[i][0] - h} ${q[i][1] - h * t[i]} ${q[i]}`
        }
        return d
    }
    readonly property string todayPath: curve(series.today)
    readonly property string oldPath: curve(series.yesterday)

    Rectangle { y: root.floor; width: parent.width; height: 1; color: Theme.line }
    Shape {
        anchors.fill: parent
        preferredRendererType: Shape.CurveRenderer
        ShapePath {
            strokeColor: "transparent"
            fillGradient: LinearGradient {
                y1: 0; y2: root.floor
                GradientStop { position: 0; color: Qt.alpha(Theme.text, 0.13) }
                GradientStop { position: 1; color: Qt.alpha(Theme.text, 0) }
            }
            PathSvg { path: root.todayPath ? root.todayPath + `L${root.px(root.here.h)} ${root.floor}L${root.px(Math.max(root.first, root.series.today[0].h))} ${root.floor}Z` : "" }
        }
        ShapePath {
            strokeColor: Theme.text3; strokeWidth: 1.5; fillColor: "transparent"
            strokeStyle: ShapePath.DashLine; dashPattern: [1.5, 3]; capStyle: ShapePath.RoundCap
            PathSvg { path: root.oldPath }
        }
        ShapePath {
            strokeColor: Theme.text; strokeWidth: 2; fillColor: "transparent"
            capStyle: ShapePath.RoundCap; joinStyle: ShapePath.RoundJoin
            PathSvg { path: root.todayPath }
        }
    }
    Rectangle { x: root.px(root.here.h); width: 1; height: root.floor; color: Theme.text; opacity: 0.2; visible: root.todayPath }
    Rectangle {
        visible: root.todayPath
        x: root.px(root.here.h) - 5; y: root.py(root.here.n) - 5
        width: 11; height: 11; radius: 6
        color: Theme.text; border.width: 2; border.color: Theme.panel
    }
    Txt {
        readonly property bool fits: root.px(root.here.h) + 10 + implicitWidth < root.width
        x: fits ? root.px(root.here.h) + 9 : root.px(root.here.h) - implicitWidth - 9
        y: -3
        visible: root.todayPath
        text: `${root.series.now} ${root.series.now === 1 ? "car" : "cars"} now`
        font.pixelSize: 12; font.weight: Font.DemiBold
    }
    Txt {
        // Above the highest point of yesterday that today's line has not reached.
        readonly property var best: root.series.yesterday.filter(p => p.h > root.here.h + 1.5 && p.h < 22.5).reduce((a, b) => !a || b.n > a.n ? b : a, null)
        visible: !!best && best.n > 0
        x: best ? root.px(best.h) - implicitWidth / 2 : 0
        y: best ? root.py(best.n) - 20 : 0
        text: "Yesterday"; font.pixelSize: 12; color: Theme.text3
    }
    Repeater {
        model: { const hours = []; for (let h = Math.ceil(root.first / 2) * 2; h <= 22; h += 2) hours.push(h); return hours }
        Txt {
            required property int modelData
            x: Math.min(root.width - implicitWidth, Math.max(0, root.px(modelData) - implicitWidth / 2))
            y: root.floor + 5
            text: String(modelData).padStart(2, "0") + ":00"
            font.pixelSize: 11; color: Theme.text3
        }
    }
}
