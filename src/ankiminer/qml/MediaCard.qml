import QtQuick
import QtQuick.Layouts

// A video in the library: last frame, where you stopped, how much you understand, i+1 lines.
Card {
    id: card
    required property var media
    property bool removable: false
    signal openRequested()
    signal removeRequested()

    function clock(s) {
        s = Math.max(0, Math.floor(s))
        const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), sec = s % 60
        return (h ? h + ":" + (m < 10 ? "0" : "") : "") + m + ":" + (sec < 10 ? "0" : "") + sec
    }

    implicitHeight: column.implicitHeight + 8
    color: hover.hovered ? Theme.surface2 : Theme.surface
    Behavior on color { ColorAnimation { duration: 90 } }

    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
    TapHandler { onTapped: card.openRequested() }

    ColumnLayout {
        id: column
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 8 }
        spacing: 0

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: width * 9 / 16
            radius: Math.max(3, Theme.radius - 4)
            color: Theme.surface2
            clip: true

            Image {
                anchors.fill: parent
                source: card.media.thumbnail
                fillMode: Image.PreserveAspectCrop
                asynchronous: true
                visible: status === Image.Ready
            }
            Icon {
                anchors.centerIn: parent
                visible: !card.media.thumbnail
                glyph: card.media.kind === "youtube" ? "play" : "subtitles"
                color: Theme.faint
                sourceSize: Qt.size(32, 32)
            }
            Rectangle {  // source
                x: 8; y: 8
                width: srcText.implicitWidth + 14; height: 20; radius: 4
                color: "#a6000000"
                Text { id: srcText; anchors.centerIn: parent; color: "white"; font.pixelSize: 11; font.weight: Font.Medium
                       text: card.media.kind === "youtube" ? "YouTube" : "local file" }
            }
            Rectangle {  // where you stopped
                visible: card.media.duration > 0
                anchors { right: parent.right; bottom: parent.bottom; margins: 8; bottomMargin: 10 }
                width: timeText.implicitWidth + 12; height: 20; radius: 4
                color: "#a6000000"
                Text { id: timeText; anchors.centerIn: parent; color: "white"; font.pixelSize: 11
                       text: card.clock(card.media.position) + " / " + card.clock(card.media.duration) }
            }
            Rectangle {
                anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
                height: 4
                color: "#73000000"
                Rectangle { height: parent.height; color: Theme.accent
                            width: parent.width * (card.media.duration ? Math.min(1, card.media.position / card.media.duration) : 0) }
            }
            Rectangle {  // remove from the library
                visible: card.removable && hover.hovered
                anchors { right: parent.right; top: parent.top; margins: 6 }
                width: 28; height: 28; radius: 14
                color: removeTap.hovered ? "#e6000000" : "#a6000000"
                Icon { anchors.centerIn: parent; glyph: "close"; color: "white"; sourceSize: Qt.size(14, 14) }
                HoverHandler { id: removeTap }
                TapHandler { onTapped: card.removeRequested() }
            }
        }

        Text {
            Layout.fillWidth: true
            Layout.topMargin: 10
            Layout.leftMargin: 6
            Layout.rightMargin: 6
            text: card.media.title
            elide: Text.ElideRight
            color: Theme.ink
            font.family: Theme.fontUi
            font.pixelSize: 14
            font.weight: Font.DemiBold
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.margins: 6
            Layout.topMargin: 8
            spacing: 8
            visible: card.media.hasChinese
            Text { text: Math.round(100 * card.media.coverage) + "%"; color: Theme.ink; font.pixelSize: 12; font.weight: Font.DemiBold }
            Rectangle {  // known / learning / unknown share of the words
                Layout.fillWidth: true
                height: 5; radius: 3
                color: Theme.alpha(Theme.unknown, 0.75)
                clip: true
                Row {
                    height: parent.height
                    Rectangle { height: parent.height; width: card.width * 0.6 * card.media.coverage; color: Theme.known; opacity: 0.85 }
                    Rectangle { height: parent.height; width: Math.max(2, card.width * 0.6 * card.media.learningShare); color: Theme.learning }
                }
            }
            Text { text: card.media.oneUnknown + " i+1 sentences"; color: Theme.muted; font.pixelSize: 12 }
        }
        Text {
            visible: !card.media.hasChinese
            Layout.margins: 6
            Layout.topMargin: 8
            text: "no subtitles analyzed"
            color: Theme.faint
            font.pixelSize: 12
        }
    }
}
