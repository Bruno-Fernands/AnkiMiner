import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Player side panel: the whole subtitle as a clickable transcript, and this video's statistics.
Rectangle {
    id: panel
    property int tab: 0
    property real position
    property string script
    signal seekRequested(real seconds)
    signal nextOneUnknownRequested()

    readonly property var lines: backend.videoLines
    readonly property var oneUnknown: {  // start time -> true
        const set = {}
        for (const t of (backend.videoStats.oneUnknownLines || [])) set[t] = true
        return set
    }
    // last line already started (lines are sorted)
    readonly property int currentLine: {
        let lo = 0, hi = lines.length - 1, found = -1
        while (lo <= hi) {
            const mid = (lo + hi) >> 1
            if (lines[mid].start <= position + 0.05) { found = mid; lo = mid + 1 } else hi = mid - 1
        }
        return found
    }
    onCurrentLineChanged: if (currentLine >= 0 && !transcript.moving && tab === 0) transcript.positionViewAtIndex(currentLine, ListView.Contain)

    color: Theme.bg
    Rectangle { width: 1; height: parent.height; color: Theme.line }

    ColumnLayout {
        anchors { fill: parent; leftMargin: 1 }
        spacing: 0

        Row {
            Layout.margins: 10
            spacing: 4
            Repeater {
                model: ["Legendas", "Estatísticas"]
                Rectangle {
                    required property string modelData
                    required property int index
                    width: tabText.implicitWidth + 24; height: 30; radius: 7
                    color: panel.tab === index ? Theme.surface2 : "transparent"
                    Text { id: tabText; anchors.centerIn: parent; text: modelData; font.pixelSize: 13; font.weight: Font.Medium
                           color: panel.tab === index ? Theme.ink : Theme.muted }
                    HoverHandler { cursorShape: Qt.PointingHandCursor }
                    TapHandler { onTapped: panel.tab = index }
                }
            }
        }
        Rectangle { Layout.fillWidth: true; height: 1; color: Theme.line }

        StackLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            currentIndex: panel.tab

            Item {
                ListView {
                    id: transcript
                    anchors.fill: parent
                    clip: true
                    model: panel.lines
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ScrollBar {}
                    delegate: Rectangle {
                        id: lineItem
                        required property var modelData
                        required property int index
                        readonly property bool current: index === panel.currentLine
                        readonly property var parsed: { backend.statusRevision; return backend.tokenize(backend.convertScript(modelData.text, panel.script)) }
                        width: ListView.view.width
                        height: lineRow.implicitHeight + 16
                        color: current ? Theme.alpha(Theme.accent, 0.08) : lineHover.hovered ? Theme.alpha(Theme.ink, 0.03) : "transparent"
                        Rectangle { visible: lineItem.current; width: 3; height: parent.height; color: Theme.accent }
                        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.alpha(Theme.line, 0.6) }
                        RowLayout {
                            id: lineRow
                            anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: 14; rightMargin: 12 }
                            spacing: 10
                            Text { text: playerWindow.formatTime(lineItem.modelData.start); color: Theme.faint; font.pixelSize: 12
                                   Layout.preferredWidth: 38; Layout.alignment: Qt.AlignTop; topPadding: 4 }
                            Text {
                                Layout.fillWidth: true
                                wrapMode: Text.Wrap
                                textFormat: Text.StyledText
                                font.family: Theme.hanFont(panel.script)
                                font.pixelSize: 16
                                color: Theme.ink
                                text: lineItem.parsed.tokens.map(t => t.word && t.status !== "known" && t.status !== "ignored"
                                          ? '<font color="' + Theme.status[t.status] + '">' + playerWindow.escapeHtml(t.text) + "</font>"
                                          : playerWindow.escapeHtml(t.text)).join("")
                                      + (panel.oneUnknown[lineItem.modelData.start] ? '&nbsp;&nbsp;<font color="' + Theme.accent + '" size="2"><b>i+1</b></font>' : "")
                            }
                        }
                        HoverHandler { id: lineHover; cursorShape: Qt.PointingHandCursor }
                        TapHandler { onTapped: panel.seekRequested(lineItem.modelData.start) }
                    }
                }
                Text {
                    visible: panel.lines.length === 0
                    anchors { fill: parent; margins: 20 }
                    wrapMode: Text.WordWrap
                    text: backend.videoStatsMessage || "Sem legenda."
                    color: Theme.muted
                    font.pixelSize: 13
                }
            }

            VideoStatsPanel {
                stats: backend.videoStats
                message: backend.videoStatsMessage
                script: panel.script
                onSeekRequested: seconds => panel.seekRequested(seconds)
                onNextOneUnknownRequested: panel.nextOneUnknownRequested()
            }
        }
    }
}
