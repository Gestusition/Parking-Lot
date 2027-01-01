import QtQuick
import QtQuick.Controls

// Asks for the right plate of a visit.
Popup {
    id: root
    property int visit: 0
    property string plate
    signal saved()
    function ask(id, text) { visit = id; plate = text; problem.text = ""; field.text = text; open(); field.forceActiveFocus(); field.selectAll() }
    function save() {
        problem.text = app.correctPlate(visit, field.text)
        if (!problem.text) { close(); saved() }
    }
    width: 300
    padding: 16
    modal: true
    dim: false
    background: Pop { radius: 12 }
    contentItem: Column {
        spacing: 10
        Txt { text: "Correct plate"; font.weight: Font.DemiBold; font.pixelSize: 14 }
        Field { id: field; width: parent.width; placeholderText: "Plate number"; font.capitalization: Font.AllUppercase; maximumLength: 14; onAccepted: root.save(); wrong: !!problem.text }
        Txt { id: problem; width: parent.width; visible: text; color: Theme.red; wrapMode: Text.WordWrap; font.pixelSize: 12 }
        Row {
            spacing: 8
            Btn { text: "Save"; primary: true; onClicked: root.save() }
            Btn { text: "Cancel"; onClicked: root.close() }
        }
    }
}
