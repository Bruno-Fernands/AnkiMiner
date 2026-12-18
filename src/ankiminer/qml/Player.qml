import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Dialogs
import QtQuick.Effects
import QtQuick.Layouts
import AnkiMiner

ApplicationWindow {
    id: playerWindow
    required property url source
    property string audioUrl: ""  // YouTube: audio comes as its own stream
    property var subtitleFiles: []  // file URLs to load once the video opens
    property string mediaTitle: ""
    property string mediaKind: "file"  // file | youtube
    property string mediaKey: ""  // library key: local path, or the YouTube page
    property real resumeAt: 0
    property real watchedSeconds: 0
    property int sessionStartCards: 0
    readonly property bool fullscreen: visibility === Window.FullScreen
    readonly property bool narrow: width < 980  // a tiled half screen: the video gets the room

    width: 1280
    height: 800
    visible: true
    transientParent: null  // a separate window, not a dialog of the dashboard
    title: (mediaTitle ? mediaTitle + " — " : "") + "AnkiMiner — Player"
    color: Theme.bg
    font.family: Theme.fontUi
    Material.theme: Theme.dark ? Material.Dark : Material.Light
    Material.accent: Theme.accent
    Material.background: Theme.surface
    Material.foreground: Theme.ink

    function escapeHtml(s) {
        return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/\n/g, "<br>")
    }

    function subtitleHtml(tokens, selected) {
        if (backend.toneColors)  // each character in its tone's colour; status and selection are drawn under the word
            return tokens.map((t, i) => t.word
                ? '<a href="' + i + '" style="text-decoration:none">' + Array.from(t.text).map((c, k) =>
                    '<span style="color:' + Theme.toneColors[t.tones[k] || 0] + '">' + escapeHtml(c) + "</span>").join("") + "</a>"
                : escapeHtml(t.text)).join("")
        return tokens.map((t, i) => t.word
            ? '<a href="' + i + '" style="color:' + Theme.videoStatus[t.status] + ';text-decoration:'
              + (i === selected ? "underline" : "none") + '">' + escapeHtml(t.text) + "</a>"
            : escapeHtml(t.text)).join("")
    }

    // The selected word of the subtitle (underlined, or boxed in tone mode): keys 1-4 and E act on it.
    // The mouse selects the word under it and clears the selection when it leaves; Q / W select by
    // keyboard, from the line's last / first word when nothing is selected. A new line starts with none.
    property int selectedToken: -1
    function moveSelection(step) {
        const tokens = subtitleText.parsed.tokens
        const from = selectedToken >= 0 ? selectedToken : (step > 0 ? -1 : tokens.length)
        for (let i = from + step; i >= 0 && i < tokens.length; i += step)
            if (tokens[i].word) { selectedToken = i; return }
    }
    function selectedWord() {  // the popup's word when it is open, else the selected one
        if (wordPopup.opened)
            return { word: wordPopup.word, sentence: wordPopup.displaySentence, start: wordPopup.start, end: wordPopup.end }
        const t = subtitleText.parsed.tokens[selectedToken]
        return t && t.word ? { word: t.word, sentence: subtitleText.plain, start: t.start, end: t.end } : null
    }

    function openWord(tokenIndex, x) {
        const t = subtitleText.parsed.tokens[tokenIndex]
        if (t.start === wordPopup.closedStart && Date.now() - wordPopup.closedAt < 500)
            return  // this click just closed the popup of this same word: leave it closed
        player.pause()
        wordPopup.show(subtitleText.plain, subtitleText.parsed.sentence, t.word, t.start, t.end, x)
    }

    // keys 1-4: status of the selected word
    function setStatusByKey(status) {
        const w = selectedWord()
        if (w) backend.setWordStatus(w.word, status)
    }

    // E: card for the selected word
    function exportCard() {
        const w = selectedWord()
        if (w) backend.exportCard(w.word, w.sentence, w.start, w.end, Object.assign(player.clipInfo(), { mediaKey: mediaKey }))
    }

    // X: AI explanation of the selected word, shown in its popup (opened for it when closed)
    function explainWord() {
        if (!backend.aiReady) return
        if (!wordPopup.opened) {
            if (!selectedWord()) return
            openWord(selectedToken, subtitleBox.width / 2)
            if (!wordPopup.visible) return  // openWord left it closed
        }
        if (!wordPopup.aiText && !wordPopup.aiBusy) wordPopup.explain()
    }

    // analyse the whole subtitle whenever another track gets selected
    property var selectedTrack: player.subtitleTracks.find(t => t.selected) || null
    property string analyzedTrackKey: "-"
    onSelectedTrackChanged: {
        const key = selectedTrack ? selectedTrack.id + ":" + selectedTrack.externalFilename : ""
        if (key === analyzedTrackKey)
            return
        analyzedTrackKey = key
        backend.analyzeSubtitles(source, selectedTrack || {}, mediaKey)
    }

    function toggleStats() {
        if (sidePanel.shown && sidePanel.tab === 1) sidePanel.shown = false
        else { sidePanel.shown = true; sidePanel.tab = 1 }
    }

    function nextOneUnknown() {
        const times = backend.videoStats.oneUnknownLines || []
        const next = times.find(t => t > player.position + 0.5)
        if (next !== undefined || times.length)
            player.seekTo(next !== undefined ? next : times[0])  // wrap around at the end
    }

    function formatTime(s) {
        s = Math.max(0, Math.floor(s))
        const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), sec = s % 60
        const mm = (h > 0 && m < 10 ? "0" : "") + m, ss = (sec < 10 ? "0" : "") + sec
        return (h > 0 ? h + ":" : "") + mm + ":" + ss
    }

    function toggleFullscreen() {
        visibility = fullscreen ? Window.Windowed : Window.FullScreen
    }

    Component.onCompleted: {
        if (!mediaKey && mediaKind === "file")
            mediaKey = decodeURIComponent(String(source).replace(/^file:\/\//, ""))
        const name = mediaTitle || mediaKey.split("/").pop().replace(/\.[^.]+$/, "")
        mediaTitle = name
        sessionStartCards = backend.cardsMade
        resumeAt = backend.mediaOpened(mediaKey, mediaKind, name)
        player.setAudioFile(audioUrl)
        player.load(source)
    }
    Connections {
        target: player
        function onFileLoaded() {
            for (const f of playerWindow.subtitleFiles)
                player.addSubtitle(f)
            playerWindow.subtitleFiles = []  // only once
            if (playerWindow.resumeAt > 0) {
                player.seekTo(playerWindow.resumeAt)
                playerWindow.resumeAt = 0
            }
        }
    }
    onClosing: {
        backend.recordWatchTime(watchedSeconds)
        backend.mediaClosed(mediaKey, player.position, player.duration, player.clipInfo().path)
        player.shutdown()
        destroy()
    }

    // count only time actually spent playing
    Timer {
        interval: 1000
        repeat: true
        running: !player.paused && player.duration > 0
        onTriggered: playerWindow.watchedSeconds += 1
    }

    Shortcut { sequence: "1"; onActivated: setStatusByKey("known") }
    Shortcut { sequence: "2"; onActivated: setStatusByKey("learning") }
    Shortcut { sequence: "3"; onActivated: setStatusByKey("unknown") }
    Shortcut { sequence: "4"; onActivated: setStatusByKey("ignored") }
    Shortcut { sequence: "E"; onActivated: exportCard() }
    Shortcut { sequence: "X"; onActivated: explainWord() }
    Shortcut { sequence: "S"; onActivated: toggleStats() }
    Shortcut { sequence: "G"; onActivated: sidePanel.shown = !sidePanel.shown }
    Shortcut { sequence: "Q"; onActivated: moveSelection(-1) }
    Shortcut { sequence: "W"; onActivated: moveSelection(1) }
    Shortcut { sequence: "P"; onActivated: backend.setShowPinyin(!backend.showPinyin) }
    Shortcut { sequence: "T"; onActivated: backend.setToneColors(!backend.toneColors) }
    Shortcut { sequence: "N"; onActivated: nextOneUnknown() }
    Shortcut { sequence: "Space"; onActivated: player.togglePause() }
    Shortcut { sequence: "Left"; onActivated: player.subSeekPrevious() }
    Shortcut { sequence: "Right"; onActivated: player.subSeekNext() }
    Shortcut { sequence: "A"; onActivated: player.subSeekPrevious() }
    Shortcut { sequence: "D"; onActivated: player.subSeekNext() }
    Shortcut { sequence: "F"; onActivated: toggleFullscreen() }
    Shortcut {  // one Esc: two enabled shortcuts with the same key would both be ambiguous and never fire
        sequence: "Esc"
        enabled: wordPopup.opened || playerWindow.fullscreen
        onActivated: wordPopup.opened ? wordPopup.close() : playerWindow.visibility = Window.Windowed
    }

    component Chip: Rectangle {
        property alias text: chipText.text
        implicitWidth: chipText.implicitWidth + 20
        implicitHeight: 26
        radius: 13
        color: Theme.surface2
        border.color: Theme.line
        Text { id: chipText; anchors.centerIn: parent; textFormat: Text.StyledText; color: Theme.muted; font.pixelSize: 12 }
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        Rectangle {  // top bar
            visible: !playerWindow.fullscreen
            Layout.fillWidth: true
            Layout.preferredHeight: 46
            color: Theme.bg
            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.line }
            RowLayout {
                anchors { fill: parent; leftMargin: 8; rightMargin: 12 }
                spacing: 8
                AppButton { kind: "ghost"; iconName: "back"; text: "Home"; implicitHeight: 32; onClicked: playerWindow.close() }
                Text { text: playerWindow.mediaTitle; color: Theme.ink; font.pixelSize: 14; font.weight: Font.DemiBold
                       elide: Text.ElideRight; Layout.fillWidth: true }
                Chip {
                    visible: backend.videoStats.hasChinese === true
                    text: "<b><font color='" + Theme.ink + "'>" + Math.round(100 * (backend.videoStats.coverage || 0)) + "%</font></b> known"
                }
                Chip {
                    visible: backend.videoStats.hasChinese === true
                    text: "<b><font color='" + Theme.ink + "'>" + (backend.videoStats.oneUnknownLines || []).length + "</font></b> i+1 sentences"
                }
                Chip {
                    visible: backend.videoStats.hasChinese !== true && backend.videoStatsMessage !== ""
                    text: backend.videoStatsMessage
                }
                Chip {
                    visible: !playerWindow.narrow
                    text: "<b><font color='" + Theme.ink + "'>" + (backend.cardsMade - playerWindow.sessionStartCards) + "</font></b> cards this session"
                }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0

            Item {  // video
                id: videoArea
                Layout.fillWidth: true
                Layout.fillHeight: true

                Rectangle { anchors.fill: parent; color: "black" }
                MpvPlayer {
                    id: player
                    objectName: "player"
                    anchors.fill: parent
                }

                MouseArea {
                    anchors.fill: parent
                    onClicked: player.togglePause()
                    onDoubleClicked: playerWindow.toggleFullscreen()
                }

                Column {
                    id: subtitleBox  // the popup opens above it, pinyin line included
                    anchors.bottom: parent.bottom
                    anchors.bottomMargin: parent.height * 0.06
                    anchors.horizontalCenter: parent.horizontalCenter
                    width: parent.width * 0.9
                    spacing: 2
                    // dark halo around the 1 px outline, so the subtitle reads on bright frames too: a wide one here,
                    // stacked on a tight one on each line (a layer takes a single effect)
                    layer.enabled: true
                    layer.effect: MultiEffect { shadowEnabled: true; shadowColor: "black"; shadowBlur: 0.6; blurMax: 16; shadowVerticalOffset: 1 }
                    component TightHalo: MultiEffect { shadowEnabled: true; shadowColor: "black"; shadowBlur: 0.25; blurMax: 6 }

                    Text {  // pinyin line (P)
                        visible: backend.showPinyin && text !== ""
                        width: parent.width
                        horizontalAlignment: Text.AlignHCenter
                        wrapMode: Text.Wrap
                        text: backend.showPinyin ? backend.sentencePinyin(subtitleText.plain) : ""
                        color: "#e6ffffff"
                        style: Text.Outline
                        styleColor: "black"
                        layer.enabled: true
                        layer.effect: TightHalo {}
                        font.pixelSize: Math.max(15, subtitleText.font.pixelSize * 0.42)
                        font.weight: Font.Medium
                    }
                    Text {
                        id: subtitleText
                        objectName: "subtitle"
                        property string plain: backend.convertScript(player.subtitle, backend.subtitleScript)
                        property var parsed: { backend.statusRevision; return backend.tokenize(plain) }
                        property point lastMouse
                        width: parent.width
                        horizontalAlignment: Text.AlignHCenter
                        wrapMode: Text.Wrap
                        textFormat: Text.RichText
                        text: playerWindow.subtitleHtml(parsed.tokens, playerWindow.selectedToken)
                        property string selectionLine: ""  // the line the selection belongs to
                        onParsedChanged: {
                            const t = parsed.tokens[playerWindow.selectedToken]
                            if (plain !== selectionLine || !t || !t.word) {  // a new line (or one just segmented)
                                selectionLine = plain
                                playerWindow.selectedToken = -1
                            }
                        }
                        onHoveredLinkChanged: playerWindow.selectedToken = hoveredLink !== "" ? parseInt(hoveredLink) : -1
                        onLinkActivated: link => playerWindow.openWord(parseInt(link), lastMouse.x)
                        HoverHandler {
                            cursorShape: subtitleText.hoveredLink ? Qt.PointingHandCursor : Qt.ArrowCursor
                            onPointChanged: subtitleText.lastMouse = point.position
                        }
                        color: "white"
                        style: Text.Outline
                        styleColor: "black"
                        layer.enabled: true
                        layer.effect: TightHalo {}
                        font.pixelSize: Math.max(24, videoArea.height * 0.06)
                        font.family: Theme.hanFont(backend.subtitleScript)

                        // Tone mode: a bar under each learning / unknown word, and a soft box behind the selected one.
                        // Text can't tell where a character is, so an invisible TextEdit with the same layout measures it.
                        TextEdit {
                            id: measure
                            visible: false
                            width: parent.width
                            horizontalAlignment: parent.horizontalAlignment
                            wrapMode: parent.wrapMode
                            textFormat: TextEdit.RichText
                            font: parent.font
                            text: backend.toneColors ? parent.text : ""
                        }
                        property var marks: {
                            measure.width; measure.contentWidth; measure.contentHeight  // measure again after each layout: a wider box moves centred text without changing its size
                            if (!backend.toneColors || measure.length < parsed.sentence.length) return []  // not laid out yet
                            const out = []
                            parsed.tokens.forEach((t, i) => {
                                const bar = t.status === "unknown" || t.status === "learning"
                                if (!t.word || (!bar && i !== playerWindow.selectedToken)) return
                                // one piece per line: a word can wrap in the middle
                                let piece = null
                                for (let p = t.start; p < t.end; p++) {
                                    const r = measure.positionToRectangle(p)
                                    const next = measure.positionToRectangle(p + 1)
                                    const right = next.y === r.y ? next.x : r.x + font.pixelSize
                                    if (piece && piece.y === r.y) piece.right = right
                                    else out.push(piece = { x: r.x, right: right, y: r.y, h: r.height, i: i, status: t.status, bar: bar })
                                }
                            })
                            return out
                        }
                        Repeater {
                            model: subtitleText.marks
                            Item {
                                z: -1  // behind the characters
                                x: modelData.x; y: modelData.y; width: modelData.right - modelData.x; height: modelData.h
                                Rectangle {  // the selected word
                                    visible: modelData.i === playerWindow.selectedToken
                                    anchors { fill: parent; margins: -4 }
                                    radius: 6
                                    color: "#38ffffff"
                                }
                                Rectangle {  // learning / unknown
                                    visible: modelData.bar
                                    width: parent.width - 4; x: 2
                                    height: Math.max(3, subtitleText.font.pixelSize * 0.09)
                                    y: parent.height - height / 2
                                    radius: height / 2
                                    color: Theme.videoStatus[modelData.status]
                                    border { width: 1; color: "#80000000" }
                                }
                            }
                        }
                    }
                }

                Text {
                    visible: !backend.dictionaryReady
                    anchors { top: parent.top; left: parent.left; margins: 12 }
                    text: backend.dictionaryMessage
                    color: "white"
                    font.pixelSize: 13
                    Rectangle { anchors { fill: parent; margins: -6 } z: -1; color: "#b0000000"; radius: 4 }
                }

                Rectangle {  // result of the last card export; stays a few seconds
                    visible: backend.exportMessage !== "" && (backend.exportingCard || hideTimer.running)
                    anchors { right: parent.right; top: parent.top; margins: 14 }
                    width: Math.min(toast.implicitWidth + 24, parent.width - 28)
                    height: toast.implicitHeight + 16
                    radius: Theme.radius
                    color: Theme.surface
                    border.color: Theme.line
                    Text {
                        id: toast
                        anchors.centerIn: parent
                        width: Math.min(implicitWidth, parent.width - 24)
                        wrapMode: Text.WordWrap
                        text: backend.exportMessage
                        color: Theme.ink
                        font.pixelSize: 13
                        onTextChanged: hideTimer.restart()
                    }
                    Timer { id: hideTimer; interval: 4000 }
                }
            }

            SidePanel {
                id: sidePanel
                visible: !playerWindow.fullscreen && shown
                property bool shown: !playerWindow.narrow
                Layout.fillHeight: true
                Layout.preferredWidth: 340
                position: player.position
                script: backend.subtitleScript
                onSeekRequested: seconds => player.seekTo(seconds)
                onNextOneUnknownRequested: playerWindow.nextOneUnknown()
            }
        }

        Rectangle {  // controls
            visible: !playerWindow.fullscreen
            Layout.fillWidth: true
            Layout.preferredHeight: 88
            color: Theme.bg
            Rectangle { width: parent.width; height: 1; color: Theme.line }

            ColumnLayout {
                anchors { fill: parent; leftMargin: 16; rightMargin: 16; topMargin: 10; bottomMargin: 10 }
                spacing: 6

                SeekBar {
                    Layout.fillWidth: true
                    position: player.position
                    duration: player.duration
                    marks: backend.videoStats.oneUnknownLines || []
                    onSeekRequested: seconds => player.seekTo(seconds)
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 6
                    AppButton { kind: "ghost"; iconName: "prev"; Accessible.name: "Previous subtitle"
                                ToolTip.visible: hovered; ToolTip.text: "Previous subtitle (←)"; onClicked: player.subSeekPrevious() }
                    AppButton { kind: "secondary"; iconName: player.paused ? "play" : "pause"; Accessible.name: player.paused ? "Play" : "Pause"
                                onClicked: player.togglePause() }
                    AppButton { kind: "ghost"; iconName: "next"; Accessible.name: "Next subtitle"
                                ToolTip.visible: hovered; ToolTip.text: "Next subtitle (→)"; onClicked: player.subSeekNext() }
                    Text {
                        Layout.leftMargin: 6
                        visible: playerWindow.width > 560
                        textFormat: Text.StyledText
                        text: "<font color='" + Theme.ink + "'>" + formatTime(player.position) + "</font> / " + formatTime(player.duration)
                        color: Theme.muted
                        font.pixelSize: 13
                    }
                    Item { Layout.fillWidth: true }

                    ComboBox {
                        id: trackBox
                        visible: playerWindow.width > 720
                        Layout.preferredWidth: playerWindow.narrow ? 150 : 200
                        Layout.preferredHeight: 40
                        model: player.subtitleTracks
                        textRole: "label"
                        valueRole: "id"
                        displayText: count ? currentText : "No subtitles"
                        currentIndex: player.subtitleTracks.findIndex(t => t.selected)
                        onActivated: player.selectSubtitle(currentValue)
                        ToolTip.visible: hovered
                        ToolTip.text: "Subtitle track"
                    }
                    AppButton { kind: "ghost"; iconName: "subtitles"; Accessible.name: "Open subtitle file"
                                ToolTip.visible: hovered; ToolTip.text: "Open subtitle file"; onClicked: subtitleDialog.open() }
                    ComboBox {
                        visible: !playerWindow.narrow
                        Layout.preferredWidth: 196
                        Layout.preferredHeight: 40
                        model: [
                            { value: "original", text: "Original" },
                            { value: "simplified", text: "简体 Simplified" },
                            { value: "traditional", text: "繁體 Traditional" }
                        ]
                        textRole: "text"
                        valueRole: "value"
                        currentIndex: ["original", "simplified", "traditional"].indexOf(backend.subtitleScript)
                        onActivated: backend.setSubtitleScript(currentValue)
                        ToolTip.visible: hovered
                        ToolTip.text: "Subtitle script"
                    }
                    AppButton { kind: backend.showPinyin ? "primary" : "secondary"; text: "Pinyin"; shortcutHint: "P"
                                onClicked: backend.setShowPinyin(!backend.showPinyin) }
                    AppButton { kind: backend.toneColors ? "primary" : "secondary"; text: "Tones"; shortcutHint: "T"
                                ToolTip.visible: hovered; ToolTip.text: "Tone colors: 1 red, 2 yellow, 3 green, 4 blue, neutral gray"
                                onClicked: backend.setToneColors(!backend.toneColors) }
                    AppButton { kind: sidePanel.shown ? "secondary" : "ghost"; iconName: "panel"; Accessible.name: "Side panel"
                                ToolTip.visible: hovered; ToolTip.text: "Subtitles and statistics (G)"; onClicked: sidePanel.shown = !sidePanel.shown }
                    AppButton { kind: "ghost"; iconName: "fullscreen"; Accessible.name: "Fullscreen"
                                ToolTip.visible: hovered; ToolTip.text: "Fullscreen (F)"; onClicked: playerWindow.toggleFullscreen() }
                }
            }
        }
    }

    WordPopup {
        id: wordPopup
        script: backend.subtitleScript
        anchorItem: subtitleBox
        onExportRequested: playerWindow.exportCard()
    }

    FileDialog {
        id: subtitleDialog
        title: "Choose a subtitle file"
        nameFilters: ["Subtitles (*.srt *.ass *.ssa *.vtt)", "All files (*)"]
        onAccepted: player.addSubtitle(selectedFile)
    }
}
