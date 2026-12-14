import QtQuick
import QtQuick.Layouts

// Small caps label over a block, with an optional note or link on the right.
RowLayout {
    id: label
    property string text
    property string note: ""
    property bool noteIsLink: false
    signal noteClicked()
    spacing: 8

    Text {
        text: Theme.fontHeading === Theme.fontUi ? label.text.toUpperCase() : label.text
        color: Theme.fontHeading === Theme.fontUi ? Theme.muted : Theme.ink
        font.family: Theme.fontHeading
        font.pixelSize: Theme.fontHeading === Theme.fontUi ? 12 : 16
        font.weight: Font.DemiBold
        font.letterSpacing: Theme.fontHeading === Theme.fontUi ? 0.8 : 0
    }
    Item { Layout.fillWidth: true }
    Text {
        visible: label.note !== ""
        text: label.note
        color: noteHover.hovered && label.noteIsLink ? Theme.ink : Theme.faint
        font.pixelSize: 13
        HoverHandler { id: noteHover; cursorShape: label.noteIsLink ? Qt.PointingHandCursor : Qt.ArrowCursor }
        TapHandler { enabled: label.noteIsLink; onTapped: label.noteClicked() }
    }
}
