import QtQuick
import QtQuick.Layouts

// A number with its label and a hint; the hint may start with a few words in the accent colour.
Card {
    property string label
    property string value
    property string hint
    property string strong: ""  // first words of the hint, in the accent colour
    Layout.fillWidth: true
    Layout.preferredWidth: 1
    implicitHeight: 104
    Column {
        anchors { fill: parent; margins: 16; leftMargin: 18 }
        spacing: 2
        Text { text: label; color: Theme.muted; font.pixelSize: 13; font.weight: Font.Medium }
        Text { text: value; color: Theme.ink; font.family: Theme.fontHeading; font.pixelSize: 30; font.weight: Theme.headingWeight; topPadding: 2 }
        Text {
            width: parent.width
            elide: Text.ElideRight
            textFormat: Text.StyledText
            color: Theme.faint
            font.pixelSize: 12
            text: (strong ? '<b><font color="' + Theme.accent + '">' + strong + "</font></b> " : "") + hint
        }
    }
}
