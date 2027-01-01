pragma Singleton
import QtQuick

// All colours. Green belongs to free spaces and amber to alerts; everything else is neutral.
QtObject {
    readonly property bool dark: app.dark
    readonly property color canvas: dark ? "#0d0d0f" : "#f5f5f3"
    readonly property color panel: dark ? "#151517" : "#ffffff"
    readonly property color side: dark ? "#1a1a1d" : "#f8f8f6"
    readonly property color hover: dark ? "#222226" : "#ebebe8"
    readonly property color soft: dark ? "#1b1b1e" : "#f4f4f2"   // under the pointer, lighter than hover
    readonly property color board: dark ? "#1a1a1d" : "#f1f1ee"  // behind the plan
    readonly property color line: dark ? "#14ffffff" : "#1415151a"
    readonly property color faint: dark ? "#0dffffff" : "#0d15151a"
    readonly property color edge: dark ? "#1cffffff" : "#1a15151a"
    readonly property color text: dark ? "#f3f3f5" : "#17171b"
    readonly property color text2: dark ? "#b0b1b8" : "#585960"
    readonly property color text3: dark ? "#8b8c95" : "#6f7078"
    readonly property color green: dark ? "#56d68a" : "#15803d"
    readonly property color greenFill: dark ? "#3ccb78" : "#22a652"
    readonly property color greenSoft: dark ? "#203ccb78" : "#1722a652"
    readonly property color amber: dark ? "#f5b14c" : "#b45309"
    readonly property color amberSoft: dark ? "#1ff5b14c" : "#1ff59e0b"
    readonly property color red: dark ? "#ff8a80" : "#b42318"
    readonly property color button: dark ? "#ededf0" : "#17171b"
    readonly property color buttonInk: dark ? "#121214" : "#ffffff"
    readonly property color car: dark ? "#45464d" : "#c9cacf"
    readonly property color carGlass: dark ? "#2b2c31" : "#8f929b"
    readonly property color carRoof: dark ? "#565861" : "#aeb0b7"
    readonly property color shadow: dark ? "#b0000000" : "#2b15151a"

    function mix(a, b, share) {
        return Qt.rgba(a.r + (b.r - a.r) * share, a.g + (b.g - a.g) * share, a.b + (b.b - a.b) * share, 1)
    }
}
