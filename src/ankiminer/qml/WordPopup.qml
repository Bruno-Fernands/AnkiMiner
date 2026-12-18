import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Dictionary card for a clicked subtitle word.
Popup {
    id: popup
    required property string script
    required property Item anchorItem
    signal exportRequested()

    property string displaySentence: ""  // as shown on screen (original / simplified / traditional)
    property string sentence: ""  // simplified, same offsets as displaySentence
    property string word: ""
    property int start: 0
    property int end: 0
    property var alternatives: []
    property real centerX: 0  // where the click was, in the popup parent's coordinates
    property real anchorTop: 0  // top of the subtitle; mapToItem isn't reactive, so it is measured on each show()
    readonly property string displayed: displaySentence.substring(start, end)
    // dictionary words inside the selection, explained when the selection itself isn't in any dictionary
    readonly property var parts: alternatives.filter(a => a.start >= start && a.end <= end && a.end - a.start < end - start)
    readonly property var info: {
        backend.statusRevision
        backend.dictionaries
        return word ? backend.lookup(word, displayed) : ({ status: "none", frequencies: [], dictionaries: [] })
    }

    function show(displayText, simplifiedSentence, clickedWord, clickedStart, clickedEnd, mouseX) {
        displaySentence = displayText
        sentence = simplifiedSentence
        const clicked = { word: clickedWord, start: clickedStart, end: clickedEnd }
        const around = backend.wordsAround(simplifiedSentence, displayText, clickedStart, clickedEnd)
        // always offer the clicked word itself, even when no dictionary has it: it is what the subtitle
        // colours, so it must be selectable to set its status
        if (!around.some(a => a.start === clickedStart && a.end === clickedEnd))
            around.unshift(clicked)
        alternatives = around
        select(clicked)
        const p = anchorItem.mapToItem(parent, mouseX, 0)
        centerX = p.x
        anchorTop = p.y
        open()
    }

    // Without CloseOnEscape Qt stops blocking the window's shortcuts (1-4, E...) while the popup is
    // open; the player's own Esc shortcut closes it instead.
    closePolicy: Popup.CloseOnPressOutside
    // A press outside closes the popup before the click on a word lands; the player uses this to
    // treat a click on the word that was open as "close" instead of opening it again.
    property real closedAt: 0
    property int closedStart: -1
    onAboutToHide: { closedAt = Date.now(); closedStart = start }  // "closed" only comes after the exit animation

    function select(w) {
        word = w.word
        start = w.start
        end = w.end
        ankiNotes = []
        backend.findAnkiNotes(word)
        aiText = backend.cachedExplanation(displaySentence.substring(start, end), displaySentence)
        aiError = ""
        aiBusy = false
    }

    // AI explanation of the word in this sentence (cached: the card's "AI explanation" field reuses it)
    property string aiText: ""
    property string aiError: ""
    property bool aiBusy: false
    function explain() {
        aiError = ""
        aiBusy = true
        backend.explainWord(displayed, displaySentence)
        scrollToEnd()
    }
    function scrollToEnd() {  // the explanation is at the bottom, below long definitions
        Qt.callLater(() => { const f = scroll.contentItem; f.contentY = Math.max(0, f.contentHeight - f.height) })
    }

    property var ankiNotes: []  // Anki notes that already hold the word
    Connections {
        target: backend
        function onAnkiNotesFound(found, ids) { if (found === popup.word) popup.ankiNotes = ids }
        function onWordExplained(word, sentence, text, error) {
            if (word !== popup.displayed || sentence !== popup.displaySentence) return
            popup.aiBusy = false
            popup.aiText = text
            popup.aiError = error
            popup.scrollToEnd()
        }
        function onCardExportChanged() {  // a card just made for this word: look again
            if (popup.opened && !backend.exportingCard) backend.findAnkiNotes(popup.word)
        }
    }

    width: Math.min(460, parent.width - 16)
    height: Math.min(implicitHeight, anchorTop - 20)
    x: Math.max(8, Math.min(parent.width - width - 8, centerX - width / 2))
    y: Math.max(8, anchorTop - height - 12)  // just above the subtitle
    padding: 18
    topPadding: 16

    background: Rectangle {
        color: Theme.surface
        border.color: Theme.line
        radius: Theme.radius + 4
        Rectangle {  // soft shadow
            z: -1
            anchors { fill: parent; margins: -1; topMargin: 4 }
            radius: parent.radius
            color: "#40000000"
        }
    }

    component Muted: Text { color: Theme.muted; font.pixelSize: 13; wrapMode: Text.Wrap; Layout.fillWidth: true }

    contentItem: ScrollView {
        id: scroll
        contentWidth: availableWidth
        clip: true

        ColumnLayout {
            width: parent.width
            spacing: 10

            RowLayout {
                Layout.fillWidth: true
                spacing: 12
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 0
                    Text { text: popup.displayed; color: Theme.ink; font.pixelSize: 42; font.family: Theme.hanFont(popup.script) }
                    Text { text: backend.pinyin(popup.word); visible: text !== ""; color: Theme.accent; font.pixelSize: 17 }
                }
                Item { Layout.fillWidth: true }  // pushes status and button to the right
                Rectangle {  // status
                        Layout.alignment: Qt.AlignTop
                        Layout.topMargin: 10
                        visible: popup.info.status !== "none"
                        implicitWidth: statusText.implicitWidth + 18; implicitHeight: 22; radius: 11
                        color: Theme.alpha(Theme.status[popup.info.status] || Theme.ink, 0.13)
                        Text { id: statusText; anchors.centerIn: parent; text: Theme.statusNames[popup.info.status] || ""
                               color: Theme.status[popup.info.status] || Theme.ink; font.pixelSize: 12; font.weight: Font.DemiBold }
                    }
                ColumnLayout {
                    Layout.alignment: Qt.AlignTop
                    Layout.topMargin: 4
                    spacing: 6
                    AppButton {
                        kind: "primary"
                        text: "Create card"
                        shortcutHint: "E"
                        enabled: !backend.exportingCard
                        onClicked: popup.exportRequested()
                    }
                    Rectangle {  // already in Anki: a click opens its notes in Anki's browser
                        Layout.alignment: Qt.AlignRight
                        visible: popup.ankiNotes.length > 0
                        implicitWidth: inAnkiRow.implicitWidth + 16; implicitHeight: 22; radius: 11
                        color: Theme.alpha(Theme.accent, inAnkiHover.hovered ? 0.2 : 0.1)
                        border.color: Theme.alpha(Theme.accent, 0.35)
                        Row {
                            id: inAnkiRow
                            anchors.centerIn: parent
                            spacing: 5
                            Icon { glyph: "cards"; color: Theme.accent; sourceSize: Qt.size(12, 12); anchors.verticalCenter: parent.verticalCenter }
                            Text { text: "In Anki" + (popup.ankiNotes.length > 1 ? " ×" + popup.ankiNotes.length : "")
                                   color: Theme.accent; font.pixelSize: 12; font.weight: Font.DemiBold }
                        }
                        HoverHandler { id: inAnkiHover; cursorShape: Qt.PointingHandCursor }
                        TapHandler { onTapped: backend.openAnkiNotes(popup.ankiNotes) }
                        ToolTip.visible: inAnkiHover.hovered
                        ToolTip.delay: 400
                        ToolTip.text: "Already in Anki: open in Anki's browser"
                    }
                }
            }

            Flow {
                Layout.fillWidth: true
                spacing: 6
                visible: popup.info.frequencies.length > 0
                Repeater {
                    model: popup.info.frequencies
                    Rectangle {
                        required property var modelData
                        width: freqText.implicitWidth + 16; height: 22; radius: 6
                        color: Theme.surface2
                        Text { id: freqText; anchors.centerIn: parent; textFormat: Text.StyledText; font.pixelSize: 12; color: Theme.muted
                               text: modelData.dictionary + "  <b><font color='" + Theme.ink + "'>" + modelData.display + "</font></b>" }
                    }
                }
            }

            Rectangle {  // status picker: keys 1-4
                Layout.fillWidth: true
                implicitHeight: 34
                radius: Math.max(4, Theme.radius - 2)
                color: "transparent"
                border.color: Theme.line
                clip: true
                RowLayout {
                    anchors.fill: parent
                    spacing: 0
                    Repeater {
                        model: ["known", "learning", "unknown", "ignored"]
                        Rectangle {
                            required property string modelData
                            required property int index
                            readonly property bool on: popup.info.status === modelData
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            color: on ? Theme.alpha(Theme.status[modelData] === Theme.ink ? Theme.accent : Theme.status[modelData], 0.16)
                                      : segHover.hovered ? Theme.alpha(Theme.ink, 0.05) : "transparent"
                            Rectangle { visible: index > 0; width: 1; height: parent.height; color: Theme.line }
                            Row {
                                anchors.centerIn: parent
                                spacing: 6
                                Text { text: index + 1; color: Theme.faint; font.pixelSize: 11; font.weight: Font.DemiBold; anchors.verticalCenter: parent.verticalCenter }
                                Text { text: Theme.statusNames[modelData]; font.pixelSize: 12; font.weight: on ? Font.DemiBold : Font.Normal
                                       color: on ? (Theme.status[modelData] === Theme.ink ? Theme.accent : Theme.status[modelData]) : Theme.muted }
                            }
                            HoverHandler { id: segHover; cursorShape: Qt.PointingHandCursor }
                            TapHandler { onTapped: backend.setWordStatus(popup.word, modelData) }
                        }
                    }
                }
            }

            Muted {
                visible: popup.info.dictionaries.length === 0
                text: "Not in any enabled dictionary." + (popup.parts.length ? " Parts:" : "")
            }
            Repeater {
                model: popup.info.dictionaries.length === 0 ? popup.parts : []
                RowLayout {
                    id: part
                    required property var modelData
                    // a character often has several readings (说 shuì / shuō): show a few, briefly
                    readonly property var entries: {
                        backend.dictionaries
                        const groups = backend.lookup(modelData.word, popup.displaySentence.substring(modelData.start, modelData.end)).dictionaries
                        return groups.length ? groups[0].entries.slice(0, 3) : []
                    }
                    Layout.fillWidth: true
                    spacing: 10
                    Text { text: popup.displaySentence.substring(part.modelData.start, part.modelData.end); color: Theme.ink
                           font.pixelSize: 22; font.family: Theme.hanFont(popup.script); Layout.alignment: Qt.AlignTop }
                    Text {
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                        textFormat: Text.StyledText
                        color: Theme.ink
                        font.pixelSize: 13
                        text: part.entries.map(e => '<font color="' + Theme.accent + '">' + e.reading + "</font> "
                                                       + e.definitions.slice(0, 2).join("; ")).join("<br>")
                    }
                }
            }

            Repeater {
                model: popup.info.dictionaries
                ColumnLayout {
                    id: group
                    required property var modelData
                    Layout.fillWidth: true
                    spacing: 3
                    Text { text: group.modelData.dictionary.toUpperCase(); color: Theme.faint; font.pixelSize: 11; font.weight: Font.DemiBold; font.letterSpacing: 0.6 }
                    Repeater {
                        model: group.modelData.entries
                        ColumnLayout {
                            required property var modelData
                            Layout.fillWidth: true
                            spacing: 1
                            Text { text: modelData.reading + (modelData.alt ? "   " + modelData.alt : ""); color: Theme.accent
                                   font.pixelSize: 15; visible: text !== "" }
                            Text {
                                Layout.fillWidth: true
                                wrapMode: Text.Wrap
                                color: Theme.ink
                                font.pixelSize: 14
                                lineHeight: 1.1
                                text: modelData.definitions.slice(0, 8).map((d, i) => (i + 1) + ". " + d).join("\n")
                            }
                        }
                    }
                }
            }

            Muted { visible: otherWords.count > 0; text: "Other words here"; Layout.topMargin: 2 }
            Flow {
                Layout.fillWidth: true
                spacing: 6
                Repeater {
                    id: otherWords
                    model: popup.alternatives.filter(a => a.start !== popup.start || a.end !== popup.end)
                    Rectangle {
                        required property var modelData
                        width: altText.implicitWidth + 20; height: 34; radius: Math.max(4, Theme.radius - 2)
                        color: altHover.hovered ? Theme.surface2 : "transparent"
                        border.color: Theme.line
                        Text { id: altText; anchors.centerIn: parent; color: Theme.ink; font.pixelSize: 17; font.family: Theme.hanFont(popup.script)
                               text: popup.displaySentence.substring(modelData.start, modelData.end) }
                        HoverHandler { id: altHover; cursorShape: Qt.PointingHandCursor }
                        TapHandler { onTapped: popup.select(modelData) }
                    }
                }
            }

            Rectangle {  // AI explanation
                Layout.fillWidth: true
                visible: backend.aiReady || popup.aiText !== ""
                implicitHeight: aiColumn.implicitHeight + 20
                radius: Math.max(4, Theme.radius - 2)
                color: Theme.surface2
                ColumnLayout {
                    id: aiColumn
                    anchors { left: parent.left; right: parent.right; top: parent.top; margins: 10; leftMargin: 12 }
                    spacing: 6
                    RowLayout {
                        Layout.fillWidth: true
                        visible: popup.aiText === ""
                        Text {
                            Layout.fillWidth: true
                            text: popup.aiBusy ? "Asking the AI…" : popup.aiError || "What does it mean in this sentence?"
                            color: popup.aiError && !popup.aiBusy ? Theme.status.unknown : Theme.muted
                            font.pixelSize: 13
                            wrapMode: Text.Wrap
                        }
                        AppButton {
                            kind: "secondary"
                            text: popup.aiError ? "Try again" : "Explain with AI"
                            shortcutHint: "X"
                            implicitHeight: 32
                            enabled: !popup.aiBusy
                            onClicked: popup.explain()
                        }
                    }
                    Text {
                        visible: popup.aiText !== ""
                        text: "AI EXPLANATION"
                        color: Theme.faint; font.pixelSize: 11; font.weight: Font.DemiBold; font.letterSpacing: 0.6
                    }
                    Text {
                        Layout.fillWidth: true
                        visible: popup.aiText !== ""
                        text: popup.aiText
                        color: Theme.ink
                        font.pixelSize: 14
                        lineHeight: 1.1
                        wrapMode: Text.Wrap
                    }
                }
            }
        }
    }
}
